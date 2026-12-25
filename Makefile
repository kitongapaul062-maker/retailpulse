.PHONY: test lint run
test:
	pytest
lint:
	ruff check .
run:
	python -m uvicorn retailpulse.main:app --host 127.0.0.1 --port 8000
