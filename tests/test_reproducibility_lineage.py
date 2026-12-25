import hashlib

from fastapi.testclient import TestClient

from retailpulse.engine import sha256_config, sha256_file
from retailpulse.main import app

client = TestClient(app)


def test_configuration_fingerprint_is_key_order_independent():
    assert sha256_config({"a": 1, "b": 2}) == sha256_config({"b": 2, "a": 1})
    assert sha256_config({"a": 1}) != sha256_config({"a": 2})


def test_file_fingerprint_streams_and_matches_standard_sha256(tmp_path):
    path = tmp_path / "payload.bin"
    payload = b"retailpulse" * 10000
    path.write_bytes(payload)
    assert sha256_file(path, chunk_size=37) == hashlib.sha256(payload).hexdigest()


def test_run_persists_reproducibility_fingerprints_and_lineage_verifies():
    uploaded = client.post(
        "/api/datasets",
        files={"file": ("fingerprint.csv", b"sku,quantity\nA,2\nB,3\n", "text/csv")},
    )
    assert uploaded.status_code == 200
    dataset_id = uploaded.json()["dataset_id"]
    assert len(uploaded.json()["source_sha256"]) == 64

    result = client.post(
        f"/api/datasets/{dataset_id}/run",
        json={"drop_duplicates": False},
    )
    assert result.status_code == 200
    run = result.json()
    for field in ("source_sha256", "config_sha256", "output_sha256"):
        assert len(run[field]) == 64

    verified = client.get(f"/api/lineage/{dataset_id}/verify")
    assert verified.status_code == 200
    assert verified.json()["integrity_status"] == "verified"
    assert verified.json()["checks"][0]["dataset_association"] is True


def test_lineage_verification_detects_modified_processed_output():
    uploaded = client.post(
        "/api/datasets",
        files={"file": ("tamper.csv", b"sku,quantity\nA,2\n", "text/csv")},
    )
    dataset_id = uploaded.json()["dataset_id"]
    result = client.post(f"/api/datasets/{dataset_id}/run", json={})
    assert result.status_code == 200

    from retailpulse.config import PROCESSED_DIR

    output = PROCESSED_DIR / result.json()["output_file"]
    output.write_text("sku,quantity\nALTERED,999\n", encoding="utf-8")
    verified = client.get(f"/api/lineage/{dataset_id}/verify")
    assert verified.json()["integrity_status"] == "warning"
    assert verified.json()["checks"][0]["output_fingerprint_matches"] is False


def test_storage_schema_has_additive_fingerprint_columns():
    from retailpulse.storage import connect

    connection = connect()
    try:
        for table, expected in {
            "datasets": {"source_sha256"},
            "runs": {"source_sha256", "config_sha256", "output_sha256"},
            "lineage": {"source_sha256", "config_sha256", "output_sha256"},
        }.items():
            columns = {
                row[0] for row in connection.execute(f'DESCRIBE "{table}"').fetchall()
            }
            assert expected.issubset(columns)
    finally:
        connection.close()
