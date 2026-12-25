import pandas as pd
import pytest

import retailpulse.engine as engine


def test_csv_iterator_yields_independent_bounded_chunks(tmp_path, monkeypatch):
    path = tmp_path / "many.csv"
    path.write_text("sku,quantity\nA,1\nB,2\nC,3\nD,4\nE,5\n", encoding="utf-8")
    monkeypatch.setattr(engine, "CSV_CHUNK_ROWS", 2)
    chunks = engine.iter_csv_chunks(path)
    first = next(chunks)
    assert len(first) == 2
    second = next(chunks)
    assert len(second) == 2
    third = next(chunks)
    assert len(third) == 1
    assert first["sku"].tolist() == ["A", "B"]
    assert second["sku"].tolist() == ["C", "D"]
    assert third["sku"].tolist() == ["E"]
    with pytest.raises(StopIteration):
        next(chunks)


def test_csv_iterator_enforces_total_row_limit(tmp_path, monkeypatch):
    path = tmp_path / "over-limit.csv"
    path.write_text("sku\nA\nB\nC\n", encoding="utf-8")
    monkeypatch.setattr(engine, "CSV_CHUNK_ROWS", 1)
    monkeypatch.setattr(engine, "MAX_DATASET_ROWS", 2)
    with pytest.raises(ValueError, match="configured limit"):
        list(engine.iter_csv_chunks(path))


def test_streaming_pipeline_deduplicates_across_chunk_boundaries(tmp_path, monkeypatch):
    processed = tmp_path / "processed"
    processed.mkdir()
    source = tmp_path / "sales.csv"
    source.write_text("sku,quantity\nA,1\nB,2\nA,1\n", encoding="utf-8")
    monkeypatch.setattr(engine, "PROCESSED_DIR", processed)
    monkeypatch.setattr(engine, "CSV_CHUNK_ROWS", 2)

    result = engine.process_dataset(
        "streaming-test-dataset",
        source,
        {"drop_duplicates": True, "convert_types": {"quantity": "integer"}},
    )

    assert result["processing_mode"] == "streaming_csv"
    assert result["input_rows"] == 3
    assert result["output_rows"] == 2
    assert result["transformations"][-1] == {
        "type": "drop_duplicates",
        "removed": 1,
    }
    output = pd.read_csv(processed / "streaming-test-dataset.csv")
    assert output["sku"].tolist() == ["A", "B"]
    assert output["quantity"].tolist() == [1, 2]


def test_streaming_pipeline_preserves_source_order_without_deduplication(tmp_path, monkeypatch):
    processed = tmp_path / "processed"
    processed.mkdir()
    source = tmp_path / "ordered.csv"
    source.write_text("sku,quantity\nC,3\nA,1\nB,2\n", encoding="utf-8")
    monkeypatch.setattr(engine, "PROCESSED_DIR", processed)
    monkeypatch.setattr(engine, "CSV_CHUNK_ROWS", 1)

    result = engine.process_dataset("streaming-order-dataset", source, {})

    assert result["input_rows"] == 3
    assert result["output_rows"] == 3
    output = pd.read_csv(processed / "streaming-order-dataset.csv")
    assert output["sku"].tolist() == ["C", "A", "B"]


def test_streaming_failure_carries_rows_read_before_transformation_error(tmp_path, monkeypatch):
    processed = tmp_path / "processed"
    processed.mkdir()
    source = tmp_path / "invalid-transform.csv"
    source.write_text("sku,quantity\nA,2\n", encoding="utf-8")
    monkeypatch.setattr(engine, "PROCESSED_DIR", processed)
    monkeypatch.setattr(engine, "CSV_CHUNK_ROWS", 1)

    with pytest.raises(engine._StreamingProcessingError) as error:
        engine.process_dataset(
            "streaming-failure-dataset",
            source,
            {"convert_types": {"not_a_column": "float"}},
        )

    assert error.value.input_rows == 1
