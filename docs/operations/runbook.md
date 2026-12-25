# Local runbook

Start: activate the virtual environment, then run `python -m uvicorn retailpulse.main:app --host 127.0.0.1 --port 8000`.

Health: visit `/api/health`.

Tests: run `pytest`.

Local state: `data/raw`, `data/processed`, and `data/retailpulse.duckdb`.

Backup: stop the application and copy the entire `data` directory to a secure location. Do not share backups containing private business data.
