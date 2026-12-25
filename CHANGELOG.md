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
