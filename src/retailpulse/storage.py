import duckdb
from .config import DB_PATH

def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(DB_PATH))
    con.execute("""
        CREATE TABLE IF NOT EXISTS datasets (
            dataset_id VARCHAR PRIMARY KEY,
            filename VARCHAR NOT NULL,
            file_type VARCHAR NOT NULL,
            row_count BIGINT NOT NULL,
            columns_json VARCHAR NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS runs (
            run_id VARCHAR PRIMARY KEY,
            dataset_id VARCHAR NOT NULL,
            status VARCHAR NOT NULL,
            input_rows BIGINT NOT NULL,
            output_rows BIGINT NOT NULL,
            quality_json VARCHAR NOT NULL,
            error_text VARCHAR,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS pipeline_configs (
            pipeline_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            dataset_id VARCHAR NOT NULL,
            config_json VARCHAR NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS lineage (
            lineage_id VARCHAR PRIMARY KEY,
            dataset_id VARCHAR NOT NULL,
            run_id VARCHAR NOT NULL,
            source_file VARCHAR NOT NULL,
            transformations_json VARCHAR NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    # Additive, restart-safe migrations. Existing records and columns are preserved.
    for table, column in (
        ("datasets", "source_sha256 VARCHAR"),
        ("runs", "source_sha256 VARCHAR"),
        ("runs", "config_sha256 VARCHAR"),
        ("runs", "output_sha256 VARCHAR"),
        ("lineage", "source_sha256 VARCHAR"),
        ("lineage", "config_sha256 VARCHAR"),
        ("lineage", "output_sha256 VARCHAR"),
    ):
        con.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column}")
    return con
