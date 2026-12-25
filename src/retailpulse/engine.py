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
        frame = read_dataset(source_path)
        input_rows = len(frame)
        transformed, applied = apply_transformations(frame, transform_config)
        report = quality_report(transformed)
        table_name = "dataset_" + dataset_id.replace("-", "")

        # Stage the file and its fingerprint before committing database metadata.
        transformed.to_csv(temp_output, index=False)
        output_sha256 = sha256_file(temp_output)

        con.execute("BEGIN TRANSACTION")
        try:
            con.register("incoming_frame", transformed)
            con.execute(f'CREATE OR REPLACE TABLE "{table_name}" AS SELECT * FROM incoming_frame')
            con.unregister("incoming_frame")
            con.execute(
                """INSERT INTO runs
                   (run_id, dataset_id, status, input_rows, output_rows, quality_json, error_text,
                    source_sha256, config_sha256, output_sha256)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [run_id, dataset_id, "success", input_rows, len(transformed),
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
            "run_id": run_id,
            "status": "success",
            "input_rows": input_rows,
            "output_rows": len(transformed),
            "quality": report,
            "transformations": applied,
            "output_file": output_path.name,
            "source_sha256": source_sha256,
            "config_sha256": config_sha256,
            "output_sha256": output_sha256,
        }
    except Exception as exc:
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
        # A backup is only retained if recovery itself failed; never silently delete it.
