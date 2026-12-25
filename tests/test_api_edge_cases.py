from fastapi.testclient import TestClient

import retailpulse.main as main_module
from retailpulse.main import app

client = TestClient(app)


def test_unknown_dataset_returns_404():
    response = client.get("/api/datasets/does-not-exist")
    assert response.status_code == 404


def test_unknown_dataset_preview_returns_404():
    response = client.get("/api/datasets/does-not-exist/preview")
    assert response.status_code == 404


def test_unknown_dataset_quality_returns_404():
    response = client.get("/api/datasets/does-not-exist/quality")
    assert response.status_code == 404


def test_unknown_run_returns_404():
    response = client.get("/api/runs/does-not-exist")
    assert response.status_code == 404


def test_unknown_pipeline_execution_returns_404():
    response = client.post("/api/pipelines/does-not-exist/run")
    assert response.status_code == 404


def test_unknown_dataset_lineage_returns_404():
    response = client.get("/api/lineage/does-not-exist")
    assert response.status_code == 404


def test_empty_upload_is_rejected():
    response = client.post(
        "/api/datasets",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert response.status_code == 400


def test_upload_size_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(main_module, "MAX_UPLOAD_BYTES", 5)
    response = client.post(
        "/api/datasets",
        files={"file": ("large.csv", b"sku,quantity\nA,2\n", "text/csv")},
    )
    assert response.status_code == 413


def test_malformed_csv_upload_is_rejected():
    response = client.post(
        "/api/datasets",
        files={"file": ("broken.csv", b"sku,sku\nA,B\n", "text/csv")},
    )
    assert response.status_code == 400


def test_invalid_pipeline_request_is_rejected():
    response = client.post(
        "/api/pipelines",
        json={"name": "", "dataset_id": "missing"},
    )
    assert response.status_code == 422
