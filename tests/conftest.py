"""Keep API integration tests isolated from a developer's local DuckDB data."""

import atexit
import os
import shutil
import tempfile

_TEST_DATA_DIR = tempfile.mkdtemp(prefix="retailpulse-test-data-")
os.environ["RETAILPULSE_DATA_DIR"] = _TEST_DATA_DIR
atexit.register(shutil.rmtree, _TEST_DATA_DIR, ignore_errors=True)
