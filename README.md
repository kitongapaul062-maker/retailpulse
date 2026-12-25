# RetailPulse

**Clarity in every record.**

RetailPulse is a local-first retail data engineering and intelligence application. It provides a working first-release foundation for importing retail datasets, validating records, applying safe transformations, storing processed data in DuckDB, and reviewing quality, analytics, execution history, and lineage.

## Status

Version 0.2.0 is an initial working release, not a production-certified service. It is designed for local development and transparent demonstration. Sample data is synthetic and is labelled as such.

## Included in this release

- CSV and JSON dataset ingestion
- Dataset preview and schema summary
- Data quality checks for missing values and duplicate rows
- Safe column rename and type-conversion transformations
- Local DuckDB persistence
- Pipeline run records, status, record counts, and error logs
- Basic sales analytics when expected retail columns are present
- Dataset lineage metadata
- FastAPI REST endpoints and interactive API documentation
- Lightweight browser dashboard
- Automated tests and GitHub Actions CI

## Requirements

- Python 3.11 or newer
- Windows, macOS, or Linux
- Internet only for the initial dependency installation; runtime data stays local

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

If PowerShell blocks activation, run `.\.venv\Scripts\python.exe -m pip install -e ".[dev]"` and then `.\.venv\Scripts\python.exe -m uvicorn retailpulse.main:app --host 127.0.0.1 --port 8000`.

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
- `POST /api/datasets/{dataset_id}/run` — validate, transform, and persist
- `GET /api/runs`
- `GET /api/analytics/summary`
- `GET /api/lineage/{dataset_id}`
- `GET /api/lineage`
- `GET /api/datasets/{dataset_id}/quality`
- `GET /api/analytics/sales`
- `GET /api/pipelines` / `POST /api/pipelines`
- `POST /api/pipelines/{pipeline_id}/run`
- `GET /api/docs/guide`

## Retail CSV columns

Analytics recognizes common column names such as `quantity`, `unit_price`, `price`, `revenue`, `sales`, `product`, `product_name`, `order_id`, and `order_date`. Unknown columns are retained.

## Data and security notes

- Uploaded source files are stored locally under `data/raw`.
- The local DuckDB database is stored at `data/retailpulse.duckdb`.
- Do not expose the development server to the public internet.
- This initial release does not include multi-user authentication, cloud deployment, scheduled jobs, external API credentials, or enterprise-grade tenant isolation.
- Do not upload confidential customer or payment data until appropriate access controls and privacy safeguards have been implemented.
- Synthetic sample data is not real retailer data.

## Development

```powershell
pip install -e ".[dev]"
pytest
ruff check .
```

See `CHANGELOG.md`, `CONTRIBUTING.md`, and `docs/` for project details.
