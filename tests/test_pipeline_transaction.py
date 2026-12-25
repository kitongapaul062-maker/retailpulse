import uuid

import pytest

from retailpulse import engine
from retailpulse.storage import connect as real_connect


class CommitFailureConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, *args):
        if sql.strip().upper() == "COMMIT":
            raise RuntimeError("simulated commit failure")
        return self.connection.execute(sql, *args)

    def register(self, *args, **kwargs):
        return self.connection.register(*args, **kwargs)

    def unregister(self, *args, **kwargs):
        return self.connection.unregister(*args, **kwargs)

    def close(self):
        return self.connection.close()


def prepare_failure(monkeypatch, tmp_path):
    processed_dir = tmp_path / "processed"
    processed_dir.mkdir()

    source = tmp_path / "source.csv"
    source.write_text("sku,quantity\nA,2\nB,3\n", encoding="utf-8")

    dataset_id = str(uuid.uuid4())
    monkeypatch.setattr(engine, "PROCESSED_DIR", processed_dir)

    def failing_connect():
        return CommitFailureConnection(real_connect())

    monkeypatch.setattr(engine, "connect", failing_connect)

    return dataset_id, source, processed_dir


def test_commit_failure_preserves_previous_processed_file(monkeypatch, tmp_path):
    dataset_id, source, processed_dir = prepare_failure(monkeypatch, tmp_path)
    output = processed_dir / f"{dataset_id}.csv"
    original_content = "previous,version\nKEEP,1\n"
    output.write_text(original_content, encoding="utf-8")

    with pytest.raises(RuntimeError, match="simulated commit failure"):
        engine.process_dataset(dataset_id, source)

    assert output.read_text(encoding="utf-8") == original_content
    assert not list(processed_dir.glob("*.tmp"))


def test_commit_failure_does_not_leave_uncommitted_output(monkeypatch, tmp_path):
    dataset_id, source, processed_dir = prepare_failure(monkeypatch, tmp_path)
    output = processed_dir / f"{dataset_id}.csv"

    with pytest.raises(RuntimeError, match="simulated commit failure"):
        engine.process_dataset(dataset_id, source)

    assert not output.exists()
    assert not list(processed_dir.glob("*.tmp"))
