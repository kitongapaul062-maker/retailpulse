# RetailPulse

**Clarity in every record.**

RetailPulse is a local-first retail data engineering and intelligence application for importing retail datasets, validating records, applying reproducible transformations, storing processed data in DuckDB, and reviewing quality, analytics, execution history, and lineage.

## Status

Version 0.3.0 is an engineering-improved local release, not a production-certified service. It is intended for local development and transparent demonstration. Sample data is synthetic and labelled as such.

## Included capabilities

- CSV and JSON dataset ingestion with upload-size and row-count limits
- UTF-8 CSV header validation, duplicate/blank column rejection, and dataset schema checks
- Dataset preview and schema summary
- Data quality checks for missing values and duplicate rows
- Validated column renaming, integer/float/string/datetime conversion, and duplicate removal
- Original source-file preservation and local DuckDB persistence
- Pipeline run records, status, input/output row counts, quality summaries, and failure messages
- Transactional persistence of processed tables, successful run records, and lineage metadata
- Reproducible transformation records linked to source datasets and run identifiers
- Basic sales analytics when recognized retail columns are present
- FastAPI REST endpoints and interactive API documentation
- Lightweight browser dashboard
- Automated tests using an isolated temporary data directory, coverage reporting, Ruff lint checks, mypy static checks, and GitHub Actions CI

## Requirements

- Python 3.11 or newer
- Windows, macOS, or Linux
- Internet only for initial dependency installation; runtime data stays local

## Quick start (Windows PowerShell)

```powershell
cd C:\Users\salom\Projects
Expand-Archive -Path "$env:USERPROFILE\Downloads\RetailPulse.zip" -DestinationPath . -Force
cd .\RetailPulse
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
python -m uvicorn retailpulse.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000` for the dashboard and `http://127.0.0.1:8000/docs` for API documentation.

If PowerShell blocks activation, use ` .\.venv\Scripts\python.exe ` in place of `python` and `pip`.

## Data ingestion limits

The defaults are configurable through environment variables:

| Variable | Default | Purpose |
|---|---:|---|
| `RETAILPULSE_MAX_UPLOAD_BYTES` | 15 MiB | Maximum uploaded file size |
| `RETAILPULSE_MAX_DATASET_ROWS` | 1,000,000 | Maximum rows accepted per dataset |
| `RETAILPULSE_CSV_CHUNK_ROWS` | 50,000 | CSV parser batch size |

CSV parsing is performed in batches and stops when the configured row ceiling is exceeded. The current transformation engine still materializes the accepted dataset as a pandas DataFrame; this is bounded ingestion, not fully streaming end-to-end processing.

## Workspace capabilities

- Data Sources: upload history, schema previews, and dataset metadata
- Pipelines: named, persisted configurations and manual execution
- Data Quality: missing-value and duplicate checks with review candidates
- Analytics: computed revenue and units for recognized retail schemas
- Lineage & Runs: transformation provenance and execution history
- Documentation: in-app operating guide and OpenAPI reference

## API outline

- `GET /api/health`
- `POST /api/datasets` — upload CSV or JSON
- `GET /api/datasets`
- `GET /api/datasets/{dataset_id}`
- `GET /api/datasets/{dataset_id}/preview`
- `GET /api/datasets/{dataset_id}/quality`
- `POST /api/datasets/{dataset_id}/run`
- `GET /api/runs` and `GET /api/runs/{run_id}`
- `GET /api/analytics/summary` and `GET /api/analytics/sales`
- `GET /api/lineage` and `GET /api/lineage/{dataset_id}`
- `GET /api/pipelines` / `POST /api/pipelines`
- `POST /api/pipelines/{pipeline_id}/run`
- `GET /api/docs/guide`

## Data and security notes

- Uploaded source files are stored locally under `data/raw`; processed CSV outputs are stored under `data/processed`.
- The local DuckDB database is stored at `data/retailpulse.duckdb`.
- The service is single-user and local-only. Do not expose the development server to the public internet.
- This release does not include multi-user authentication, cloud deployment, scheduled jobs, external API credentials, or enterprise-grade tenant isolation.
- Do not upload confidential customer or payment data until appropriate access controls and privacy safeguards have been implemented.
- Synthetic sample data is not real retailer data.

## Development

```powershell
pip install -e ".[dev]"
pytest --cov=retailpulse --cov-report=term-missing
ruff check src tests
ruff format --check .
mypy src/retailpulse
```

See `CHANGELOG.md`, `CONTRIBUTING.md`, and `docs/` for project details.
