## Unreleased — bounded-memory CSV execution

- Preserved source row order through DuckDB staging and global duplicate removal.
- Preserved the number of rows read when a batch transformation fails, so failed-run metadata remains accurate.
- Added a lazy CSV chunk iterator that enforces the configured row limit without collecting all chunks.
- Added DuckDB-backed chunk ingestion and output generation for CSV pipeline runs.
- Applied configured column renames and type conversions per batch; duplicate removal is performed globally in DuckDB across batch boundaries.
- Added bounded-batch, row-limit, and cross-batch duplicate regression tests.
- JSON pipeline execution remains in-memory; upload request buffering remains capped by the configured upload-size limit.
- Preview and detailed quality endpoints still materialize datasets; the streaming guarantee applies to CSV pipeline execution.

## Unreleased — reproducibility and lineage integrity

- Added additive DuckDB migrations for SHA-256 source, configuration, and output fingerprints.
- Added canonical, key-order-independent pipeline configuration fingerprints.
- Added chunked file hashing so fingerprint calculation does not load whole files into memory.
- Added lineage verification for dataset/run association and current source/output file integrity.
- Added regression coverage for deterministic fingerprints, persisted metadata, schema migration, and output tampering.
- Existing CSV/JSON dataframe processing remains materialized in memory; bounded-memory end-to-end pipeline execution is not yet implemented.

# Changelog

## 0.3.0
- Replaced deprecated FastAPI startup events with an application lifespan handler.
- Added strict request-model handling for unexpected pipeline fields.
- Added CSV header/schema validation, UTF-8 checks, configurable upload/row limits, and batched CSV parsing.
- Strengthened transformation validation for missing columns, rename collisions, and unsafe integer conversions.
- Added transactional DuckDB persistence for processed tables, run records, and lineage.
- Recorded failed runs with their known input row count and error detail.
- Added pipeline, lineage, failure-path, schema, and transformation regression tests.
- Added Ruff formatting and mypy static type checks to local development and CI.

## 0.2.0
- Added operational Data Sources, Pipelines, Data Quality, Analytics, Lineage & Runs, and Documentation workspace views.
- Added persisted named pipeline configurations and manual execution.
- Added schema previews, quality assessment details, calculated sales analytics, and global lineage.
- Expanded local API documentation and retained original source-file preservation.

## 0.1.0
- Initial local-first ingestion, processing, quality, DuckDB storage, and run history.
