install:
	poetry install

run:
	poetry run python -m assistant_log_analyzer

dev:
	poetry run uvicorn assistant_log_analyzer.main:app --reload --host 0.0.0.0 --port 8000

build-index:
	poetry run python scripts/build_index.py

test:
	poetry run pytest
