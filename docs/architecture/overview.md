# Architecture overview

The first release is a local monolith with clear module boundaries:

1. FastAPI exposes ingestion, dataset, run, analytics, and lineage endpoints.
2. The ingestion layer stores original uploads under `data/raw`.
3. pandas reads and transforms records while preserving the original upload.
4. quality checks calculate missing cells and duplicate rows.
5. DuckDB stores dataset metadata, run metadata, and processed tables.
6. Parquet output is written under `data/processed`.
7. The browser dashboard consumes the local API.

The first release is intentionally single-user and local-only. Multi-user identity, workspace isolation, scheduler, API key management, alert delivery, and cloud deployment are not implemented yet.
