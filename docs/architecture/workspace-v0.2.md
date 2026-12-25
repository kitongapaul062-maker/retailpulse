# Workspace 0.2

The browser workspace uses the local FastAPI service. Named pipeline configurations are stored in DuckDB. Dataset previews and quality assessments read the preserved raw source. Processing runs create DuckDB output tables and lineage records. Sales analytics query processed tables and only include recognized quantity and unit-price columns.

This remains a single-user local application. There is no authentication, scheduler, external source connector, multi-tenant isolation, or public-hosting hardening in this release.
