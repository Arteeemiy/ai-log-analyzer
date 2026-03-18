# Assistant Log Analyzer

Production-style FastAPI service for analyzing assistant/support logs from XLSX files and returning an XLSX report.

## What it does

The service accepts an input spreadsheet with support messages, normalizes it into a canonical schema, groups messages into dialog threads, evaluates whether the assistant responded meaningfully, and returns a report workbook with:

- `messages` — normalized input messages with generated `thread_id`
- `requests` — dialog-level analytics
- `summary` — aggregate metrics

Optional features can be enabled through environment variables:

- LLM-based answered/not-answered classification
- topic classification
- retrieval-augmented correctness scoring against a knowledge base index

## Expected input columns

The uploaded workbook should contain these columns on the target sheet:

- `Кто?`
- `Когда?`
- `Идентификатор пользователя`
- `Текст сообщения`

## Quick start

```bash
poetry install
cp .env.example .env
poetry run python -m assistant_log_analyzer
```

Service endpoint:

```text
POST /api/v1/logs/analyze
```

Example with curl:

```bash
curl -X POST "http://localhost:8000/api/v1/logs/analyze" \
  -F "file=@support_logs.xlsx" \
  -o report.xlsx
```

## Optional knowledge base indexing

If you want topic examples and correctness validation against a knowledge base, provide a KB spreadsheet and build the vector index:

```bash
poetry run python scripts/build_index.py
```

The KB spreadsheet is expected to have columns `Запрос` and `Ответ`.
