from fastapi.testclient import TestClient
from retailpulse.main import app

client = TestClient(app)

def test_workspace_endpoints_exist():
    assert client.get("/api/pipelines").status_code == 200
    assert client.get("/api/lineage").status_code == 200
    assert client.get("/api/analytics/sales").status_code == 200
    assert client.get("/api/docs/guide").status_code == 200

def test_upload_quality_and_preview():
    response = client.post("/api/datasets", files={"file": ("workspace_test.csv", b"product,quantity,unit_price\nTea,2,10\n", "text/csv")})
    assert response.status_code == 200
    dataset_id = response.json()["dataset_id"]
    assert client.get(f"/api/datasets/{dataset_id}/preview").status_code == 200
    quality = client.get(f"/api/datasets/{dataset_id}/quality").json()
    assert quality["report"]["row_count"] == 1
    assert client.post(f"/api/datasets/{dataset_id}/run", json={"drop_duplicates": True}).status_code == 200
