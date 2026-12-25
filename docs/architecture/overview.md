# Architecture overview

RetailPulse is a local monolith with explicit ingestion, transformation, persistence, and API boundaries:

1. FastAPI exposes dataset ingestion, previews, quality, pipeline, run, analytics, and lineage endpoints.
2. The ingestion layer preserves original uploads under `data/raw` and enforces upload-size and row-count limits.
3. pandas validates CSV headers and JSON/CSV table shape, then reads CSV input in parser batches.
4. The transformation engine validates rename mappings and type conversions, applies configured operations, and calculates output quality.
5. DuckDB stores dataset metadata, pipeline configurations, run metadata, lineage, and processed relational tables.
6. Successful table, run, and lineage writes are committed together in a DuckDB transaction; processed CSV exports are written under `data/processed`.
7. The browser dashboard consumes the local API.

CSV parsing is batched and row-limited, but accepted datasets are still materialized as pandas DataFrames during transformations. This is not a fully streaming pipeline.

The application is intentionally single-user and local-only. Multi-user identity, workspace isolation, scheduler, API key management, alert delivery, external connectors, and cloud deployment are not implemented.
