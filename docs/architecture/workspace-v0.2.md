# Workspace architecture

The browser workspace uses the local FastAPI service. Named pipeline configurations are stored in DuckDB. Dataset previews and quality assessments read the preserved raw source. Processing runs create DuckDB output tables, run records, and lineage records. Transformation details are captured with each successful run. Sales analytics query processed tables and only include recognized quantity and unit-price columns.

The service initializes its DuckDB schema through the FastAPI lifespan handler. Data ingestion enforces configurable upload and row limits, validates CSV headers, and parses CSV input in batches. The accepted frame is still materialized in pandas for transformations.

This remains a single-user local application. There is no authentication, scheduler, external source connector, multi-tenant isolation, or public-hosting hardening.
