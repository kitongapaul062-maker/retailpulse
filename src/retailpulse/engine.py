from __future__ import annotations
import json
import uuid
from pathlib import Path
import pandas as pd
from .config import RAW_DIR, PROCESSED_DIR
from .storage import connect

def quality_report(frame: pd.DataFrame) -> dict:
    missing = {str(k): int(v) for k, v in frame.isna().sum().items() if int(v) > 0}
    duplicate_rows = int(frame.duplicated().sum()) if len(frame) else 0
    return {
        "row_count": int(len(frame)),
        "column_count": int(len(frame.columns)),
        "missing_by_column": missing,
        "missing_cells": int(frame.isna().sum().sum()),
        "duplicate_rows": duplicate_rows,
        "quality_status": "warning" if missing or duplicate_rows else "passed",
    }

def read_dataset(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix == ".json":
        try:
            return pd.read_json(path)
        except ValueError:
            return pd.read_json(path, lines=True)
    raise ValueError("Only CSV and JSON files are supported.")

def apply_transformations(frame: pd.DataFrame, config: dict | None = None) -> tuple[pd.DataFrame, list]:
    config = config or {}
    result = frame.copy()
    applied = []
    rename = config.get("rename_columns", {})
    if rename:
        if not isinstance(rename, dict):
            raise ValueError("rename_columns must be an object.")
        result = result.rename(columns=rename)
        applied.append({"type": "rename_columns", "mapping": rename})
    conversions = config.get("convert_types", {})
    if conversions:
        if not isinstance(conversions, dict):
            raise ValueError("convert_types must be an object.")
        allowed = {"string", "integer", "float", "datetime"}
        for column, target in conversions.items():
            if column not in result.columns:
                raise ValueError(f"Column not found: {column}")
            if target not in allowed:
                raise ValueError(f"Unsupported target type: {target}")
            if target == "string":
                result[column] = result[column].astype("string")
            elif target == "integer":
                result[column] = pd.to_numeric(result[column], errors="raise").astype("Int64")
            elif target == "float":
                result[column] = pd.to_numeric(result[column], errors="raise")
            else:
                result[column] = pd.to_datetime(result[column], errors="raise")
            applied.append({"type": "convert_type", "column": column, "target": target})
    if config.get("drop_duplicates", False):
        before = len(result)
        result = result.drop_duplicates()
        applied.append({"type": "drop_duplicates", "removed": int(before - len(result))})
    return result, applied

def process_dataset(dataset_id: str, source_path: Path, transform_config: dict | None = None) -> dict:
    run_id = str(uuid.uuid4())
    con = connect()
    try:
        frame = read_dataset(source_path)
        input_rows = len(frame)
        transformed, applied = apply_transformations(frame, transform_config)
        report = quality_report(transformed)
        table_name = "dataset_" + dataset_id.replace("-", "")
        # Use DuckDB's parameterized registration rather than interpolating user values.
        con.register("incoming_frame", transformed)
        con.execute(f'CREATE OR REPLACE TABLE "{table_name}" AS SELECT * FROM incoming_frame')
        con.unregister("incoming_frame")
        con.execute(
            "INSERT INTO runs (run_id, dataset_id, status, input_rows, output_rows, quality_json, error_text) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [run_id, dataset_id, "success", input_rows, len(transformed), json.dumps(report), None],
        )
        con.execute(
            "INSERT INTO lineage (lineage_id, dataset_id, run_id, source_file, transformations_json) VALUES (?, ?, ?, ?, ?)",
            [str(uuid.uuid4()), dataset_id, run_id, source_path.name, json.dumps(applied)],
        )
        output_path = PROCESSED_DIR / f"{dataset_id}.csv"
        transformed.to_csv(output_path, index=False)
        return {"run_id": run_id, "status": "success", "input_rows": input_rows,
                "output_rows": len(transformed), "quality": report, "transformations": applied}
    except Exception as exc:
        con.execute(
            "INSERT INTO runs (run_id, dataset_id, status, input_rows, output_rows, quality_json, error_text) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [run_id, dataset_id, "failed", 0, 0, "{}", str(exc)[:1000]],
        )
        raise
    finally:
        con.close()
