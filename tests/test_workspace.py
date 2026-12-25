from fastapi.testclient import TestClient

from retailpulse.config import PROCESSED_DIR, RAW_DIR
from retailpulse.main import app
from retailpulse.storage import connect

client = TestClient(app)


def test_workspace_endpoints_exist():
    assert client.get("/api/pipelines").status_code == 200
    assert client.get("/api/lineage").status_code == 200
    assert client.get("/api/analytics/sales").status_code == 200
    assert client.get("/api/docs/guide").status_code == 200


def test_upload_quality_preview_pipeline_and_lineage():
    response = client.post(
        "/api/datasets",
        files={
            "file": (
                "workspace_pipeline.csv",
                b"product,quantity,unit_price\nTea,2,10\nTea,2,10\nSoap,1,5\n",
                "text/csv",
            )
        },
    )
    assert response.status_code == 200
    dataset_id = response.json()["dataset_id"]

    preview = client.get(f"/api/datasets/{dataset_id}/preview")
    assert preview.status_code == 200
    assert preview.json()["dataset"]["row_count"] == 3

    quality = client.get(f"/api/datasets/{dataset_id}/quality").json()
    assert quality["report"]["row_count"] == 3
    assert quality["report"]["duplicate_rows"] == 1

    created = client.post(
        "/api/pipelines",
        json={
            "name": "Verified retail transformation",
            "dataset_id": dataset_id,
            "rename_columns": {"product": "item_name"},
            "convert_types": {"unit_price": "float"},
            "drop_duplicates": True,
        },
    )
    assert created.status_code == 200
    pipeline_id = created.json()["pipeline_id"]

    execution = client.post(f"/api/pipelines/{pipeline_id}/run")
    assert execution.status_code == 200
    result = execution.json()
    assert result["status"] == "success"
    assert result["input_rows"] == 3
    assert result["output_rows"] == 2
    assert {item["type"] for item in result["transformations"]} == {
        "rename_columns",
        "convert_type",
        "drop_duplicates",
    }

    connection = connect()
    try:
        table_name = "dataset_" + dataset_id.replace("-", "")
        schema = connection.execute(f'DESCRIBE "{table_name}"').fetchall()
        columns = [row[0] for row in schema]
        column_types = {row[0]: row[1] for row in schema}
        stored = connection.execute(
            f'SELECT item_name, quantity, unit_price FROM "{table_name}" ORDER BY item_name'
        ).fetchall()
        assert columns == ["item_name", "quantity", "unit_price"]
        assert column_types["unit_price"] == "DOUBLE"
        assert stored == [("Soap", 1, 5.0), ("Tea", 2, 10.0)]
    finally:
        connection.close()

    assert (RAW_DIR / f"{dataset_id}.csv").exists()
    assert (PROCESSED_DIR / result["output_file"]).exists()

    lineage = client.get(f"/api/lineage/{dataset_id}").json()
    assert len(lineage) == 1
    assert lineage[0]["run_id"] == result["run_id"]
    assert [item["type"] for item in lineage[0]["transformations"]] == [
        "rename_columns",
        "convert_type",
        "drop_duplicates",
    ]


def test_failed_pipeline_is_recorded_and_does_not_create_lineage():
    uploaded = client.post(
        "/api/datasets",
        files={"file": ("failure_case.csv", b"sku,quantity\nA,2\n", "text/csv")},
    )
    dataset_id = uploaded.json()["dataset_id"]
    created = client.post(
        "/api/pipelines",
        json={
            "name": "Invalid transformation",
            "dataset_id": dataset_id,
            "convert_types": {"not_a_column": "float"},
        },
    )
    pipeline_id = created.json()["pipeline_id"]

    failed = client.post(f"/api/pipelines/{pipeline_id}/run")
    assert failed.status_code == 422
    runs = client.get("/api/runs").json()
    failed_run = next(run for run in runs if run["dataset_id"] == dataset_id)
    assert failed_run["status"] == "failed"
    assert failed_run["input_rows"] == 1
    assert "Column not found" in failed_run["error"]
    assert client.get(f"/api/lineage/{dataset_id}").json() == []


def test_pipeline_rejects_unknown_request_fields():
    response = client.post(
        "/api/pipelines",
        json={"name": "Invalid", "dataset_id": "missing", "unexpected": True},
    )
    assert response.status_code == 422
