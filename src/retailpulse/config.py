from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("RETAILPULSE_DATA_DIR", str(PROJECT_ROOT / "data")))
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DB_PATH = DATA_DIR / "retailpulse.duckdb"


def _positive_int_env(name: str, default: int) -> int:
    raw_value = os.getenv(name, str(default))
    try:
        value = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value


MAX_UPLOAD_BYTES = _positive_int_env("RETAILPULSE_MAX_UPLOAD_BYTES", 15 * 1024 * 1024)
MAX_DATASET_ROWS = _positive_int_env("RETAILPULSE_MAX_DATASET_ROWS", 1_000_000)
CSV_CHUNK_ROWS = _positive_int_env("RETAILPULSE_CSV_CHUNK_ROWS", 50_000)

for directory in (DATA_DIR, RAW_DIR, PROCESSED_DIR):
    directory.mkdir(parents=True, exist_ok=True)
