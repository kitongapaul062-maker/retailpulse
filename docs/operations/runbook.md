# Operations Runbook

## Start locally

Run the API bound to loopback only:

```powershell
.\.venv\Scripts\python.exe -m uvicorn retailpulse.main:app --app-dir src --host 127.0.0.1 --port 8000
```

Check `GET /api/health` and confirm `status` is `ok`.

## Ingestion controls

The following environment variables can be set before starting the service:

- `RETAILPULSE_MAX_UPLOAD_BYTES` — maximum upload size (default 15 MiB).
- `RETAILPULSE_MAX_DATASET_ROWS` — maximum rows per dataset (default 1,000,000).
- `RETAILPULSE_CSV_CHUNK_ROWS` — CSV parser batch size (default 50,000).

Values must be positive integers. CSV inputs must be UTF-8 and have unique, non-empty headers. The parser reads batches and enforces the row ceiling. Accepted rows are still materialized in a pandas DataFrame during transformations.

## Verify a release

```powershell
.\.venv\Scripts\python.exe -m pytest --cov=retailpulse --cov-report=term-missing
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe src/retailpulse
```

Successful pipeline runs should have a matching lineage record. Failed runs should appear in run history with an error and should not create a success lineage record.

## Data preservation

Original uploads are retained under `data/raw`. Processed outputs are stored under `data/processed`, and DuckDB metadata and processed tables are stored under `data/retailpulse.duckdb`. Back up the data directory before manual database maintenance.

## Security boundary

RetailPulse is a local, single-user development service. Bind to `127.0.0.1`; do not expose it to a public network. Do not upload confidential customer or payment information.
