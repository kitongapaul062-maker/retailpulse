# Initial security boundaries

- Bind the development server to `127.0.0.1`; do not expose it publicly.
- Uploaded filenames are replaced with generated identifiers on disk.
- Upload size is limited by `RETAILPULSE_MAX_UPLOAD_BYTES` (default 15 MiB).
- SQL values are parameterized. Dynamic table names are generated only from UUIDs.
- This release has no authentication or authorization and is not suitable for public hosting.
- Never commit secrets, private datasets, or the local DuckDB database.
