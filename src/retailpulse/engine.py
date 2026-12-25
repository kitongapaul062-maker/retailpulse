from __future__ import annotations

import csv
import hashlib
import json
import os
import uuid
from pathlib import Path
from typing import Any

import pandas as pd

from .config import CSV_CHUNK_ROWS, MAX_DATASET_ROWS, PROCESSED_DIR
from .storage import connect



def sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Return a stable SHA-256 digest without loading the complete file into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_config(config: dict[str, Any] | None) -> str:
    """Fingerprint a pipeline configuration using canonical JSON serialization."""
    canonical = json.dumps(config or {}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def quality_report(frame: pd.DataFrame) -> dict[str, Any]:
    missing = {str(key): int(value) for key, value in frame.isna().sum().items() if int(value) > 0}
    duplicate_rows = int(frame.duplicated().sum()) if len(frame) else 0
    return {
        "row_count": int(len(frame)),
        "column_count": int(len(frame.columns)),
        "missing_by_column": missing,
        "missing_cells": int(frame.isna().sum().sum()),
        "duplicate_rows": duplicate_rows,
        "quality_status": "warning" if missing or duplicate_rows else "passed",
    }


def _validate_frame(frame: pd.DataFrame, *, require_rows: bool = True) -> pd.DataFrame:
    if len(frame.columns) == 0:
        raise ValueError("Dataset has no columns.")
    names = [str(column).strip() for column in frame.columns]
    if any(not name for name in names):
        raise ValueError("Dataset contains an empty column name.")
    if len(set(names)) != len(names):
        raise ValueError("Dataset contains duplicate column names.")
    if require_rows and frame.empty:
        raise ValueError("Dataset contains no data rows.")
    frame.columns = names
    return frame


def read_dataset(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        # Validate the physical header before pandas can silently rename duplicate fields.
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as source:
                header = next(csv.reader(source), [])
        except UnicodeDecodeError as exc:
            raise ValueError("CSV must use UTF-8 encoding.") from exc
        normalized_header = [name.strip() for name in header]
        if not normalized_header or any(not name for name in normalized_header):
            raise ValueError("CSV must contain non-empty column names.")
        if len(set(normalized_header)) != len(normalized_header):
            raise ValueError("CSV contains duplicate column names.")
        # Read in bounded parser batches and enforce a row ceiling before concatenation.
        chunks: list[pd.DataFrame] = []
        total_rows = 0
        try:
            reader = pd.read_csv(path, chunksize=CSV_CHUNK_ROWS, encoding="utf-8-sig")
            try:
                for chunk in reader:
                    total_rows += len(chunk)
                    if total_rows > MAX_DATASET_ROWS:
                        raise ValueError(
                            f"Dataset exceeds the configured limit of {MAX_DATASET_ROWS:,} rows."
                        )
                    chunks.append(chunk)
            finally:
                reader.close()
        except pd.errors.EmptyDataError as exc:
            raise ValueError("CSV file is empty or has no header.") from exc
        except UnicodeDecodeError as exc:
            raise ValueError("CSV must use UTF-8 encoding.") from exc
        frame = pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame(columns=normalized_header)
        frame.columns = normalized_header
        return _validate_frame(frame)
    if suffix == ".json":
        try:
            try:
                frame = pd.read_json(path)
            except ValueError:
                frame = pd.read_json(path, lines=True)
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError(f"Invalid JSON dataset: {exc}") from exc
        if len(frame) > MAX_DATASET_ROWS:
            raise ValueError(
                f"Dataset exceeds the configured limit of {MAX_DATASET_ROWS:,} rows."
            )
        return _validate_frame(frame)
    raise ValueError("Only CSV and JSON files are supported.")



def iter_csv_chunks(path: Path):
    """Yield validated CSV batches without retaining previously yielded batches."""
    if path.suffix.lower() != ".csv":
        raise ValueError("Streaming CSV reader only supports .csv files.")
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            header = next(csv.reader(source), [])
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must use UTF-8 encoding.") from exc
    names = [name.strip() for name in header]
    if not names or any(not name for name in names):
        raise ValueError("CSV must contain non-empty column names.")
    if len(set(names)) != len(names):
        raise ValueError("CSV contains duplicate column names.")
    total = 0
    try:
        reader = pd.read_csv(path, chunksize=CSV_CHUNK_ROWS, encoding="utf-8-sig")
        try:
            for chunk in reader:
                total += len(chunk)
                if total > MAX_DATASET_ROWS:
                    raise ValueError(
                        f"Dataset exceeds the configured limit of {MAX_DATASET_ROWS:,} rows."
                    )
                chunk.columns = names
                yield _validate_frame(chunk)
        finally:
            reader.close()
    except pd.errors.EmptyDataError as exc:
        raise ValueError("CSV file is empty or has no header.") from exc
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must use UTF-8 encoding.") from exc
    if total == 0:
        raise ValueError("Dataset contains no data rows.")

def apply_transformations(
    frame: pd.DataFrame, config: dict[str, Any] | None = None
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    config = config or {}
    result = frame.copy()
    applied: list[dict[str, Any]] = []

    rename = config.get("rename_columns", {})
    if not isinstance(rename, dict):
        raise ValueError("rename_columns must be an object.")
    if rename:
        normalized_rename = {str(source): str(target).strip() for source, target in rename.items()}
        missing = sorted(set(normalized_rename) - set(result.columns))
        if missing:
            raise ValueError(f"Columns not found for rename: {', '.join(missing)}")
        if any(not target for target in normalized_rename.values()):
            raise ValueError("New column names cannot be empty.")
        final_columns = [
            normalized_rename.get(column, column) for column in result.columns
        ]
        if len(set(final_columns)) != len(final_columns):
            raise ValueError("Column rename would create duplicate column names.")
        result = result.rename(columns=normalized_rename)
        applied.append({"type": "rename_columns", "mapping": normalized_rename})

    conversions = config.get("convert_types", {})
    if not isinstance(conversions, dict):
        raise ValueError("convert_types must be an object.")
    allowed = {"string", "integer", "float", "datetime"}
    for column, target in conversions.items():
        if column not in result.columns:
            raise ValueError(f"Column not found: {column}")
        if target not in allowed:
            raise ValueError(f"Unsupported target type: {target}")
        try:
            if target == "string":
                result[column] = result[column].astype("string")
            elif target == "integer":
                numeric = pd.to_numeric(result[column], errors="raise")
                non_null = numeric.dropna()
                if not non_null.empty and not (non_null % 1 == 0).all():
                    raise ValueError("Values contain fractional numbers.")
                result[column] = numeric.astype("Int64")
            elif target == "float":
                result[column] = pd.to_numeric(result[column], errors="raise").astype("float64")
            else:
                result[column] = pd.to_datetime(result[column], errors="raise")
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Cannot convert column '{column}' to {target}: {exc}") from exc
        applied.append({"type": "convert_type", "column": column, "target": target})

    if not isinstance(config.get("drop_duplicates", False), bool):
        raise ValueError("drop_duplicates must be a boolean.")
    if config.get("drop_duplicates", False):
        before = len(result)
        result = result.drop_duplicates().reset_index(drop=True)
        applied.append({"type": "drop_duplicates", "removed": int(before - len(result))})

    return result, applied


def _sql_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


class _StreamingProcessingError(ValueError):
    """Carry the number of source rows read when a streaming run fails."""

    def __init__(self, message: str, input_rows: int) -> None:
        super().__init__(message)
        self.input_rows = input_rows


def _process_csv_stream(
    con: Any, dataset_id: str, source_path: Path, transform_config: dict[str, Any] | None,
    temp_output: Path,
) -> tuple[int, int, dict[str, Any], list[dict[str, Any]]]:
    """Process CSV batches with DuckDB staging and stable source-row ordering."""
    config = dict(transform_config or {})
    requested_dedupe = config.pop("drop_duplicates", False)
    if not isinstance(requested_dedupe, bool):
        raise ValueError("drop_duplicates must be a boolean.")
    staging = "rp_stage_" + uuid.uuid4().hex
    final_table = "dataset_" + dataset_id.replace("-", "")
    input_rows = 0
    applied: list[dict[str, Any]] = []
    columns: list[str] | None = None
    ordinal_column = "__rp_internal_row_order__"
    try:
        for chunk in iter_csv_chunks(source_path):
            row_offset = input_rows
            input_rows += len(chunk)
            transformed, steps = apply_transformations(chunk, config)
            if columns is None:
                columns = [str(column) for column in transformed.columns]
                while ordinal_column in columns:
                    ordinal_column += "_"
                applied = steps
            elif [str(column) for column in transformed.columns] != columns:
                raise ValueError("CSV chunk schema changed during processing.")

            # Store the original zero-based row position so SQL operations never
            # reorder records, including DISTINCT operations spanning chunks.
            staged_chunk = transformed.copy()
            staged_chunk[ordinal_column] = range(row_offset, input_rows)
            con.register("rp_incoming_chunk", staged_chunk)
            try:
                if row_offset == 0:
                    con.execute(
                        f"CREATE TABLE {_sql_identifier(staging)} AS "
                        "SELECT * FROM rp_incoming_chunk"
                    )
                else:
                    con.execute(
                        f"INSERT INTO {_sql_identifier(staging)} SELECT * FROM rp_incoming_chunk"
                    )
            finally:
                con.unregister("rp_incoming_chunk")

        if not columns:
            raise ValueError("Dataset contains no data rows.")

        quoted = ", ".join(_sql_identifier(column) for column in columns)
        ordinal = _sql_identifier(ordinal_column)
        rank_column = "__rp_internal_keep_row__"
        while rank_column in columns:
            rank_column += "_"
        rank_identifier = _sql_identifier(rank_column)
        if requested_dedupe:
            before = input_rows
            con.execute(
                f"CREATE OR REPLACE TABLE {_sql_identifier(final_table)} AS "
                f"SELECT {quoted} FROM ("
                f"SELECT {quoted}, {ordinal}, ROW_NUMBER() OVER ("
                f"PARTITION BY {quoted} ORDER BY {ordinal}) AS {rank_identifier} "
                f"FROM {_sql_identifier(staging)}"
                f") WHERE {rank_identifier} = 1 ORDER BY {ordinal}"
            )
            output_rows = int(con.execute(
                f"SELECT COUNT(*) FROM {_sql_identifier(final_table)}"
            ).fetchone()[0])
            applied.append({"type": "drop_duplicates", "removed": before - output_rows})
        else:
            con.execute(
                f"CREATE OR REPLACE TABLE {_sql_identifier(final_table)} AS "
                f"SELECT {quoted} FROM {_sql_identifier(staging)} ORDER BY {ordinal}"
            )
            output_rows = input_rows

        missing_expr = ", ".join(
            f"COUNT(*) FILTER (WHERE {_sql_identifier(column)} IS NULL) AS {_sql_identifier(column)}"
            for column in columns
        )
        missing_values = con.execute(
            f"SELECT {missing_expr} FROM {_sql_identifier(final_table)}"
        ).fetchone()
        missing = {
            column: int(value)
            for column, value in zip(columns, missing_values)
            if value
        }
        duplicate_rows = int(con.execute(
            f"SELECT COALESCE(SUM(n - 1), 0) FROM "
            f"(SELECT COUNT(*) AS n FROM {_sql_identifier(final_table)} "
            f"GROUP BY {quoted} HAVING COUNT(*) > 1)"
        ).fetchone()[0])
        report = {
            "row_count": output_rows,
            "column_count": len(columns),
            "missing_by_column": missing,
            "missing_cells": sum(missing.values()),
            "duplicate_rows": duplicate_rows,
            "quality_status": "warning" if missing or duplicate_rows else "passed",
        }
        destination = str(temp_output.resolve()).replace("'", "''")
        con.execute(
            f"COPY {_sql_identifier(final_table)} TO '{destination}' "
            "(FORMAT CSV, HEADER TRUE)"
        )
        con.execute(f"DROP TABLE {_sql_identifier(staging)}")
        return input_rows, output_rows, report, applied
    except Exception as exc:
        try:
            con.execute(f"DROP TABLE IF EXISTS {_sql_identifier(staging)}")
        except Exception:
            pass
        if isinstance(exc, _StreamingProcessingError):
            raise
        raise _StreamingProcessingError(str(exc), input_rows) from exc


def process_dataset(
    dataset_id: str, source_path: Path, transform_config: dict[str, Any] | None = None
) -> dict[str, Any]:
    run_id = str(uuid.uuid4())
    input_rows = 0
    temp_output = PROCESSED_DIR / f".{dataset_id}.{run_id}.tmp"
    output_path = PROCESSED_DIR / f"{dataset_id}.csv"
    backup_output = PROCESSED_DIR / f".{dataset_id}.{run_id}.bak"
    con = connect()
    source_sha256 = sha256_file(source_path)
    config_sha256 = sha256_config(transform_config)
    backup_created = False
    output_installed = False
    try:
        table_name = "dataset_" + dataset_id.replace("-", "")
        con.execute("BEGIN TRANSACTION")
        if source_path.suffix.lower() == ".csv":
            input_rows, output_rows, report, applied = _process_csv_stream(
                con, dataset_id, source_path, transform_config, temp_output
            )
        else:
            frame = read_dataset(source_path)
            input_rows = len(frame)
            transformed, applied = apply_transformations(frame, transform_config)
            report = quality_report(transformed)
            output_rows = len(transformed)
            transformed.to_csv(temp_output, index=False)
            con.register("incoming_frame", transformed)
            con.execute(
                f'CREATE OR REPLACE TABLE "{table_name}" AS SELECT * FROM incoming_frame'
            )
            con.unregister("incoming_frame")
        output_sha256 = sha256_file(temp_output)

        try:
            con.execute(
                """INSERT INTO runs
                   (run_id, dataset_id, status, input_rows, output_rows, quality_json, error_text,
                    source_sha256, config_sha256, output_sha256)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [run_id, dataset_id, "success", input_rows, output_rows,
                 json.dumps(report), None, source_sha256, config_sha256, output_sha256],
            )
            con.execute(
                """INSERT INTO lineage
                   (lineage_id, dataset_id, run_id, source_file, transformations_json,
                    source_sha256, config_sha256, output_sha256)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [str(uuid.uuid4()), dataset_id, run_id, source_path.name, json.dumps(applied),
                 source_sha256, config_sha256, output_sha256],
            )
            if output_path.exists():
                os.replace(output_path, backup_output)
                backup_created = True
            os.replace(temp_output, output_path)
            output_installed = True
            con.execute("COMMIT")
        except Exception:
            try:
                con.execute("ROLLBACK")
            except Exception:
                pass
            if backup_created and backup_output.exists():
                if output_path.exists():
                    output_path.unlink()
                os.replace(backup_output, output_path)
                backup_created = False
            elif output_installed and output_path.exists():
                output_path.unlink()
            raise

        if backup_created:
            backup_output.unlink(missing_ok=True)
        return {
            "run_id": run_id, "status": "success", "input_rows": input_rows,
            "output_rows": output_rows, "quality": report, "transformations": applied,
            "output_file": output_path.name, "source_sha256": source_sha256,
            "config_sha256": config_sha256, "output_sha256": output_sha256,
            "processing_mode": "streaming_csv" if source_path.suffix.lower() == ".csv" else "in_memory_json",
        }
    except Exception as exc:
        input_rows = max(input_rows, getattr(exc, "input_rows", 0))
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        try:
            con.execute(
                """INSERT INTO runs
                   (run_id, dataset_id, status, input_rows, output_rows, quality_json, error_text,
                    source_sha256, config_sha256)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [run_id, dataset_id, "failed", input_rows, 0, "{}", str(exc)[:1000],
                 source_sha256, config_sha256],
            )
        except Exception:
            pass
        raise
    finally:
        con.close()
        temp_output.unlink(missing_ok=True)
