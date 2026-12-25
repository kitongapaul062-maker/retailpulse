from __future__ import annotations
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from . import __version__
from .config import RAW_DIR, PROCESSED_DIR, MAX_UPLOAD_BYTES
from .storage import connect
from .engine import read_dataset, quality_report, process_dataset, sha256_file

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    connection = connect()
    connection.close()
    yield


app = FastAPI(
    title="RetailPulse API",
    version=__version__,
    description="Local-first retail data intelligence and engineering workspace.",
    lifespan=lifespan,
)

class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rename_columns: dict[str, str] = Field(default_factory=dict)
    convert_types: dict[str, str] = Field(default_factory=dict)
    drop_duplicates: bool = False


class PipelineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    dataset_id: str = Field(min_length=1)
    rename_columns: dict[str, str] = Field(default_factory=dict)
    convert_types: dict[str, str] = Field(default_factory=dict)
    drop_duplicates: bool = False

@app.get("/", response_class=HTMLResponse)
def dashboard() -> str:
    return (Path(__file__).resolve().parents[2] / "frontend" / "index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health() -> dict[str, str]:
    con=connect()
    try:
        con.execute("SELECT 1")
        return {"status":"ok","service":"RetailPulse","version":__version__,"storage":"DuckDB","mode":"local"}
    finally: con.close()

@app.post("/api/datasets")
async def upload_dataset(file: UploadFile = File(...)) -> dict[str, Any]:
    filename=Path(file.filename or "").name
    suffix=Path(filename).suffix.lower()
    if suffix not in {".csv",".json"}: raise HTTPException(400,"Only .csv and .json uploads are accepted.")
    content=await file.read(MAX_UPLOAD_BYTES+1)
    if len(content)>MAX_UPLOAD_BYTES: raise HTTPException(413,f"Upload exceeds {MAX_UPLOAD_BYTES} bytes.")
    if not content:
        raise HTTPException(400, "The uploaded file is empty.")
    dataset_id = str(uuid.uuid4())
    path = RAW_DIR / f"{dataset_id}{suffix}"
    try:
        path.write_bytes(content)
    except OSError as exc:
        raise HTTPException(500, "Unable to store the uploaded dataset locally.") from exc
    try:
        frame=read_dataset(path)
        if len(frame.columns) == 0:
            raise ValueError("Dataset has no columns.")
    except (ValueError, OSError, UnicodeError) as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(400, f"Could not parse dataset: {str(exc)[:300]}") from exc
    con=connect()
    try:
        source_sha256 = sha256_file(path)
        con.execute(
            """INSERT INTO datasets
               (dataset_id,filename,file_type,row_count,columns_json,source_sha256)
               VALUES (?,?,?,?,?,?)""",
            [dataset_id, filename, suffix[1:], len(frame),
             json.dumps([str(c) for c in frame.columns]), source_sha256],
        )
    finally: con.close()
    return {"dataset_id":dataset_id,"filename":filename,"rows":len(frame),"columns":[str(c) for c in frame.columns],"quality":quality_report(frame),"source_sha256":source_sha256}

@app.get("/api/datasets")
def list_datasets() -> list[dict[str, Any]]:
    con=connect()
    try:
        rows=con.execute("SELECT dataset_id,filename,file_type,row_count,columns_json,created_at FROM datasets ORDER BY created_at DESC").fetchall()
        return [{"dataset_id":r[0],"filename":r[1],"file_type":r[2],"row_count":r[3],"columns":json.loads(r[4]),"created_at":str(r[5]),"source_sha256":r[6],"config_sha256":r[7],"output_sha256":r[8]} for r in rows]
    finally: con.close()

def dataset_meta(dataset_id: str) -> dict[str, Any]:
    con=connect()
    try: r=con.execute("SELECT dataset_id,filename,file_type,row_count,columns_json,created_at FROM datasets WHERE dataset_id=?",[dataset_id]).fetchone()
    finally: con.close()
    if not r: raise HTTPException(404,"Dataset not found.")
    return {"dataset_id":r[0],"filename":r[1],"file_type":r[2],"row_count":r[3],"columns":json.loads(r[4]),"created_at":str(r[5])}

def raw_path(meta: dict[str, Any]) -> Path: return RAW_DIR/(meta["dataset_id"]+("." + meta["file_type"]))

@app.get("/api/datasets/{dataset_id}")
def get_dataset(dataset_id: str) -> dict[str, Any]: return dataset_meta(dataset_id)

@app.get("/api/datasets/{dataset_id}/preview")
def preview_dataset(dataset_id: str, limit: int = 20) -> dict[str, Any]:
    meta=dataset_meta(dataset_id); frame=read_dataset(raw_path(meta))
    return {"dataset":meta,"columns":[{"name":str(c),"dtype":str(frame[c].dtype),"nullable":bool(frame[c].isna().any())} for c in frame.columns],
            "rows":frame.head(max(1,min(limit,100))).fillna("").to_dict(orient="records")}

@app.get("/api/datasets/{dataset_id}/quality")
def dataset_quality(dataset_id: str) -> dict[str, Any]:
    meta=dataset_meta(dataset_id); frame=read_dataset(raw_path(meta)); report=quality_report(frame)
    missing=[{"column":str(c),"missing":int(n)} for c,n in frame.isna().sum().items() if n]
    duplicates=frame[frame.duplicated(keep=False)].fillna("").head(100).to_dict(orient="records")
    return {"dataset_id":dataset_id,"report":report,"missing_columns":missing,"rejected_records":duplicates,
            "rules":[{"rule":"required dataset columns","status":"passed" if len(frame.columns)>0 else "failed"},
                     {"rule":"no missing cells","status":"passed" if report["missing_cells"]==0 else "warning"},
                     {"rule":"no duplicate rows","status":"passed" if report["duplicate_rows"]==0 else "warning"}]}

@app.post("/api/datasets/{dataset_id}/run")
def run_dataset(dataset_id: str, request: RunRequest) -> dict[str, Any]:
    meta=dataset_meta(dataset_id)
    try: return process_dataset(dataset_id,raw_path(meta),request.model_dump())
    except Exception as exc: raise HTTPException(422,f"Pipeline failed: {str(exc)[:500]}")

@app.get("/api/runs")
def list_runs(limit: int = 100) -> list[dict[str, Any]]:
    con=connect()
    try:
        rows=con.execute(
            """SELECT run_id,dataset_id,status,input_rows,output_rows,quality_json,error_text,
                      created_at,source_sha256,config_sha256,output_sha256
               FROM runs ORDER BY created_at DESC LIMIT ?""",
            [max(1,min(limit,500))],
        ).fetchall()
        return [{"run_id":r[0],"dataset_id":r[1],"status":r[2],"input_rows":r[3],"output_rows":r[4],"quality":json.loads(r[5]),"error":r[6],"created_at":str(r[7]),"source_sha256":r[8],"config_sha256":r[9],"output_sha256":r[10]} for r in rows]
    finally: con.close()

@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    for r in list_runs(500):
        if r["run_id"]==run_id: return r
    raise HTTPException(404,"Run not found.")

@app.get("/api/pipelines")
def list_pipelines() -> list[dict[str, Any]]:
    con=connect()
    try:
        rows=con.execute("SELECT pipeline_id,name,dataset_id,config_json,created_at FROM pipeline_configs ORDER BY created_at DESC").fetchall()
        return [{"pipeline_id":r[0],"name":r[1],"dataset_id":r[2],"config":json.loads(r[3]),"created_at":str(r[4])} for r in rows]
    finally: con.close()

@app.post("/api/pipelines")
def create_pipeline(req: PipelineConfig) -> dict[str, Any]:
    dataset_meta(req.dataset_id); pid=str(uuid.uuid4()); cfg=req.model_dump(exclude={"name","dataset_id"})
    con=connect()
    try: con.execute("INSERT INTO pipeline_configs(pipeline_id,name,dataset_id,config_json) VALUES(?,?,?,?)",[pid,req.name,req.dataset_id,json.dumps(cfg)])
    finally: con.close()
    return {"pipeline_id":pid,"name":req.name,"dataset_id":req.dataset_id,"config":cfg,"status":"saved"}

@app.post("/api/pipelines/{pipeline_id}/run")
def execute_pipeline(pipeline_id: str) -> dict[str, Any]:
    con=connect()
    try: row=con.execute("SELECT dataset_id,config_json FROM pipeline_configs WHERE pipeline_id=?",[pipeline_id]).fetchone()
    finally: con.close()
    if not row: raise HTTPException(404,"Pipeline not found.")
    meta=dataset_meta(row[0])
    try: return process_dataset(row[0],raw_path(meta),json.loads(row[1]))
    except Exception as exc: raise HTTPException(422,f"Pipeline failed: {str(exc)[:500]}")

@app.get("/api/analytics/summary")
def analytics_summary() -> dict[str, int]:
    con=connect()
    try:
        d = con.execute(
            "SELECT COUNT(*),COALESCE(SUM(row_count),0) FROM datasets"
        ).fetchone() or (0, 0)
        r = con.execute(
            "SELECT COUNT(*),COUNT(*) FILTER(WHERE status='success'),"
            "COUNT(*) FILTER(WHERE status='failed') FROM runs"
        ).fetchone() or (0, 0, 0)
        return {"datasets":d[0],"source_rows":d[1],"runs":r[0],"successful_runs":r[1],"failed_runs":r[2]}
    finally: con.close()

@app.get("/api/analytics/sales")
def sales_analytics() -> dict[str, Any]:
    con=connect()
    try:
        tables=con.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main'").fetchall()
        output=[]
        for (table,) in tables:
            if not str(table).startswith("dataset_"): continue
            cols=[r[0] for r in con.execute(f' DESCRIBE "{table}"').fetchall()]
            lower={c.lower():c for c in cols}
            qty=next((lower[x] for x in ("quantity","qty","units") if x in lower),None)
            price=next((lower[x] for x in ("unit_price","price","selling_price") if x in lower),None)
            product=next((lower[x] for x in ("product","product_name","item","sku") if x in lower),None)
            if qty and price:
                q=f'SELECT SUM(TRY_CAST("{qty}" AS DOUBLE)*TRY_CAST("{price}" AS DOUBLE)),SUM(TRY_CAST("{qty}" AS DOUBLE)) FROM "{table}"'
                revenue, units = con.execute(q).fetchone() or (0, 0)
                by_product=[]
                if product:
                    by_product=con.execute(f'SELECT CAST("{product}" AS VARCHAR),SUM(TRY_CAST("{qty}" AS DOUBLE)*TRY_CAST("{price}" AS DOUBLE)) AS revenue FROM "{table}" GROUP BY 1 ORDER BY 2 DESC LIMIT 20').fetchall()
                output.append({"table":table,"revenue":float(revenue or 0),"units":float(units or 0),"product_revenue":[{"product":x[0],"revenue":float(x[1] or 0)} for x in by_product],"basis":"calculated from processed dataset"})
        return {"datasets":output,"note":"Only datasets with recognized quantity and unit-price columns are included. Values are computed from processed tables."}
    finally: con.close()

@app.get("/api/lineage")
def all_lineage() -> list[dict[str, Any]]:
    con=connect()
    try:
        rows=con.execute(
            """SELECT l.dataset_id,d.filename,l.run_id,l.source_file,l.transformations_json,
                      l.created_at,l.source_sha256,l.config_sha256,l.output_sha256
               FROM lineage l LEFT JOIN datasets d ON d.dataset_id=l.dataset_id
               ORDER BY l.created_at DESC LIMIT 500"""
        ).fetchall()
        return [{"dataset_id":r[0],"filename":r[1],"run_id":r[2],"source_file":r[3],"transformations":json.loads(r[4]),"created_at":str(r[5]),"source_sha256":r[6],"config_sha256":r[7],"output_sha256":r[8]} for r in rows]
    finally: con.close()

@app.get("/api/lineage/{dataset_id}")
def get_lineage(dataset_id: str) -> list[dict[str, Any]]:
    dataset_meta(dataset_id); con=connect()
    try:
        rows=con.execute(
            """SELECT run_id,source_file,transformations_json,created_at,
                      source_sha256,config_sha256,output_sha256
               FROM lineage WHERE dataset_id=? ORDER BY created_at DESC""",
            [dataset_id],
        ).fetchall()
        return [{"run_id":r[0],"source_file":r[1],"transformations":json.loads(r[2]),"created_at":str(r[3]),"source_sha256":r[4],"config_sha256":r[5],"output_sha256":r[6]} for r in rows]
    finally: con.close()

@app.get("/api/lineage/{dataset_id}/verify")
def verify_dataset_lineage(dataset_id: str) -> dict[str, Any]:
    """Check run association and compare recorded source/output hashes to disk."""
    meta = dataset_meta(dataset_id)
    source = raw_path(meta)
    output = PROCESSED_DIR / f"{dataset_id}.csv"
    con = connect()
    try:
        rows = con.execute(
            """SELECT l.run_id,l.dataset_id,r.dataset_id,r.status,
                      l.source_sha256,r.source_sha256,l.config_sha256,r.config_sha256,
                      l.output_sha256,r.output_sha256
               FROM lineage l LEFT JOIN runs r ON r.run_id=l.run_id
               WHERE l.dataset_id=? ORDER BY l.created_at DESC LIMIT 1""",
            [dataset_id],
        ).fetchall()
    finally:
        con.close()

    checks = []
    current_source_hash = sha256_file(source) if source.exists() else None
    current_output_hash = sha256_file(output) if output.exists() else None
    for row in rows:
        checks.append({
            "run_id": row[0],
            "dataset_association": row[1] == row[2] == dataset_id,
            "run_successful": row[3] == "success",
            "source_fingerprint_matches": bool(row[4] and row[4] == row[5] == current_source_hash),
            "configuration_fingerprint_matches": bool(row[6] and row[6] == row[7]),
            "output_fingerprint_matches": bool(row[8] and row[8] == row[9] == current_output_hash),
        })
    valid = bool(checks) and all(
        item["dataset_association"] and item["run_successful"]
        and item["source_fingerprint_matches"]
        and item["configuration_fingerprint_matches"]
        and item["output_fingerprint_matches"]
        for item in checks
    )
    return {
        "dataset_id": dataset_id,
        "integrity_status": "verified" if valid else ("no_lineage" if not checks else "warning"),
        "lineage_records": len(checks),
        "checks": checks,
    }


@app.get("/api/docs/guide")
def documentation() -> dict[str, Any]:
    return {"product":"RetailPulse","version":__version__,"sections":[
      {"title":"Import data","text":"Upload UTF-8 CSV or JSON files in Data Sources. Upload size and row limits are enforced; original uploads are preserved under data/raw."},
      {"title":"Build a pipeline","text":"Create a named pipeline for a dataset. Configure column renames, supported type conversions, and duplicate removal."},
      {"title":"Quality","text":"Quality checks report missing cells and duplicate rows. Duplicate records are surfaced as review candidates, not automatically discarded."},
      {"title":"Analytics","text":"Sales totals are computed only when recognized quantity and unit-price columns are present."},
      {"title":"Lineage","text":"Each successful run records source, canonical configuration, and output SHA-256 fingerprints. The lineage verification endpoint checks run association and current file fingerprints. Failed runs are recorded separately."},
      {"title":"Local safety","text":"The service is single-user and local-only. Do not expose it publicly or upload sensitive customer/payment information."}
    ]}
