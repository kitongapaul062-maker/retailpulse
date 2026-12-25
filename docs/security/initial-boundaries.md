# Initial security boundaries

- Bind the development server to `127.0.0.1`; do not expose it publicly.
- Uploaded filenames are replaced with generated identifiers on disk.
- Upload size is limited by `RETAILPULSE_MAX_UPLOAD_BYTES` (default 15 MiB).
- Dataset rows are limited by `RETAILPULSE_MAX_DATASET_ROWS` (default 1,000,000).
- CSV parsing uses `RETAILPULSE_CSV_CHUNK_ROWS` (default 50,000) parser batches; transformations still materialize accepted data in memory.
- CSV inputs must be UTF-8 and use unique, non-empty column names.
- SQL values are parameterized. Dynamic table names are generated only from server-created UUIDs.
- This release has no authentication or authorization and is not suitable for public hosting.
- Never commit secrets, private datasets, or the local DuckDB database.
