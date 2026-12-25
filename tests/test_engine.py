import pandas as pd
import pytest

from retailpulse.engine import apply_transformations, quality_report, read_dataset


def test_quality_report_detects_missing_and_duplicates():
    frame = pd.DataFrame({"sku": ["A", "A"], "quantity": [2, None]})
    report = quality_report(frame)
    assert report["row_count"] == 2
    assert report["missing_cells"] == 1
    assert report["duplicate_rows"] == 0
    assert report["quality_status"] == "warning"


def test_transformations_rename_convert_and_dedupe():
    frame = pd.DataFrame({"qty": ["2", "2"], "item": ["Tea", "Tea"]})
    result, applied = apply_transformations(
        frame,
        {
            "rename_columns": {"qty": "quantity"},
            "convert_types": {"quantity": "integer"},
            "drop_duplicates": True,
        },
    )
    assert list(result.columns) == ["quantity", "item"]
    assert len(result) == 1
    assert str(result["quantity"].dtype) == "Int64"
    assert applied[-1] == {"type": "drop_duplicates", "removed": 1}


def test_unknown_column_conversion_fails():
    with pytest.raises(ValueError, match="Column not found"):
        apply_transformations(pd.DataFrame({"a": [1]}), {"convert_types": {"missing": "float"}})


def test_rename_rejects_missing_source_and_collisions():
    frame = pd.DataFrame({"a": [1], "b": [2]})
    with pytest.raises(ValueError, match="Columns not found"):
        apply_transformations(frame, {"rename_columns": {"missing": "x"}})
    with pytest.raises(ValueError, match="duplicate column"):
        apply_transformations(frame, {"rename_columns": {"a": "b"}})


def test_integer_conversion_rejects_fractional_values():
    with pytest.raises(ValueError, match="fractional"):
        apply_transformations(
            pd.DataFrame({"quantity": ["1.5"]}),
            {"convert_types": {"quantity": "integer"}},
        )


def test_read_dataset_rejects_duplicate_csv_headers(tmp_path):
    path = tmp_path / "duplicate.csv"
    path.write_text("sku,sku\nA,B\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate column"):
        read_dataset(path)


def test_read_dataset_rejects_blank_csv_headers(tmp_path):
    path = tmp_path / "blank.csv"
    path.write_text("sku,\nA,B\n", encoding="utf-8")
    with pytest.raises(ValueError, match="non-empty column"):
        read_dataset(path)


def test_read_dataset_enforces_configured_row_limit(tmp_path, monkeypatch):
    import retailpulse.engine as engine

    path = tmp_path / "too_many_rows.csv"
    path.write_text("sku,quantity\nA,1\nB,2\n", encoding="utf-8")
    monkeypatch.setattr(engine, "CSV_CHUNK_ROWS", 1)
    monkeypatch.setattr(engine, "MAX_DATASET_ROWS", 1)
    with pytest.raises(ValueError, match="configured limit"):
        engine.read_dataset(path)
