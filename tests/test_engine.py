import pandas as pd
import pytest
from retailpulse.engine import quality_report, apply_transformations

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
        frame, {"rename_columns": {"qty": "quantity"},
                "convert_types": {"quantity": "integer"}, "drop_duplicates": True}
    )
    assert list(result.columns) == ["quantity", "item"]
    assert len(result) == 1
    assert str(result["quantity"].dtype) == "Int64"
    assert len(applied) == 3

def test_unknown_column_conversion_fails():
    with pytest.raises(ValueError, match="Column not found"):
        apply_transformations(pd.DataFrame({"a": [1]}), {"convert_types": {"missing": "float"}})
