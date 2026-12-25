import pandas as pd
import pytest

from retailpulse.engine import apply_transformations, quality_report, read_dataset


def test_json_array_dataset_is_read(tmp_path):
    path = tmp_path / "sales.json"
    path.write_text('[{"sku":"A","quantity":2},{"sku":"B","quantity":3}]', encoding="utf-8")
    frame = read_dataset(path)
    assert frame.shape == (2, 2)
    assert list(frame.columns) == ["sku", "quantity"]


def test_json_lines_dataset_is_read(tmp_path):
    path = tmp_path / "sales.json"
    path.write_text('{"sku":"A","quantity":2}\n{"sku":"B","quantity":3}\n', encoding="utf-8")
    frame = read_dataset(path)
    assert len(frame) == 2
    assert frame["sku"].tolist() == ["A", "B"]


def test_malformed_json_is_rejected(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text('{"sku": "A",', encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON"):
        read_dataset(path)


def test_empty_csv_is_rejected(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        read_dataset(path)


def test_csv_with_header_but_no_rows_is_rejected(tmp_path):
    path = tmp_path / "header_only.csv"
    path.write_text("sku,quantity\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no data rows"):
        read_dataset(path)


def test_non_utf8_csv_is_rejected(tmp_path):
    path = tmp_path / "invalid_encoding.csv"
    path.write_bytes(b"sku,name\nA,\xff\n")
    with pytest.raises(ValueError, match="UTF-8"):
        read_dataset(path)


def test_unsupported_dataset_extension_is_rejected(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("not a dataset", encoding="utf-8")
    with pytest.raises(ValueError, match="Only CSV and JSON"):
        read_dataset(path)


def test_transformations_do_not_mutate_source_frame():
    source = pd.DataFrame({"quantity": ["2", "3"], "sku": ["A", "B"]})
    original = source.copy(deep=True)
    result, _ = apply_transformations(
        source,
        {"convert_types": {"quantity": "integer"}, "rename_columns": {"sku": "item"}},
    )
    pd.testing.assert_frame_equal(source, original)
    assert "item" in result.columns
    assert str(result["quantity"].dtype) == "Int64"


def test_string_conversion():
    result, applied = apply_transformations(
        pd.DataFrame({"sku": [101, 102]}),
        {"convert_types": {"sku": "string"}},
    )
    assert str(result["sku"].dtype) == "string"
    assert applied == [{"type": "convert_type", "column": "sku", "target": "string"}]


def test_float_conversion():
    result, _ = apply_transformations(
        pd.DataFrame({"price": ["10.5", "20"]}),
        {"convert_types": {"price": "float"}},
    )
    assert result["price"].tolist() == [10.5, 20.0]


def test_datetime_conversion():
    result, _ = apply_transformations(
        pd.DataFrame({"sold_at": ["2026-01-01", "2026-01-02"]}),
        {"convert_types": {"sold_at": "datetime"}},
    )
    assert pd.api.types.is_datetime64_any_dtype(result["sold_at"])


def test_invalid_numeric_conversion_is_rejected():
    with pytest.raises(ValueError, match="Cannot convert"):
        apply_transformations(
            pd.DataFrame({"quantity": ["two"]}),
            {"convert_types": {"quantity": "integer"}},
        )


def test_unsupported_conversion_type_is_rejected():
    with pytest.raises(ValueError, match="Unsupported target type"):
        apply_transformations(
            pd.DataFrame({"quantity": ["2"]}),
            {"convert_types": {"quantity": "decimal"}},
        )


def test_rename_configuration_must_be_object():
    with pytest.raises(ValueError, match="rename_columns must be an object"):
        apply_transformations(pd.DataFrame({"a": [1]}), {"rename_columns": ["a"]})


def test_conversion_configuration_must_be_object():
    with pytest.raises(ValueError, match="convert_types must be an object"):
        apply_transformations(pd.DataFrame({"a": [1]}), {"convert_types": ["a"]})


def test_empty_rename_target_is_rejected():
    with pytest.raises(ValueError, match="cannot be empty"):
        apply_transformations(pd.DataFrame({"a": [1]}), {"rename_columns": {"a": " "}})


def test_duplicate_setting_must_be_boolean():
    with pytest.raises(ValueError, match="must be a boolean"):
        apply_transformations(pd.DataFrame({"a": [1]}), {"drop_duplicates": "yes"})


def test_quality_report_passes_clean_data():
    report = quality_report(pd.DataFrame({"sku": ["A", "B"], "quantity": [1, 2]}))
    assert report["quality_status"] == "passed"
    assert report["missing_cells"] == 0
    assert report["duplicate_rows"] == 0


def test_quality_report_counts_all_duplicate_rows():
    report = quality_report(pd.DataFrame({"sku": ["A", "A", "A"]}))
    assert report["duplicate_rows"] == 2
    assert report["quality_status"] == "warning"


def test_identical_inputs_produce_identical_transformed_data():
    source = pd.DataFrame({"sku": ["A", "A", "B"], "quantity": ["2", "2", "3"]})
    config = {"convert_types": {"quantity": "integer"}, "drop_duplicates": True}
    first, first_steps = apply_transformations(source, config)
    second, second_steps = apply_transformations(source, config)
    pd.testing.assert_frame_equal(first, second)
    assert first_steps == second_steps
