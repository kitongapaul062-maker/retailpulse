from fastapi.testclient import TestClient

from retailpulse.main import app

client = TestClient(app)


def test_health_and_lifespan():
    with TestClient(app) as lifespan_client:
        response = lifespan_client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["version"] == "0.3.0"


def test_rejects_unsupported_upload():
    response = client.post(
        "/api/datasets",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400
