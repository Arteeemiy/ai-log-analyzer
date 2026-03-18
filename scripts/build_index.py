from assistant_log_analyzer.clients.vector_store_client import VectorStoreClient
from assistant_log_analyzer.config import get_settings
from assistant_log_analyzer.services.kb_service import convert_kb_xlsx_to_jsonl
from assistant_log_analyzer.services.retrieval_service import build_index_from_jsonl


def main() -> None:
    settings = get_settings()
    if settings.kb_xlsx_path:
        rows = convert_kb_xlsx_to_jsonl(settings.kb_xlsx_path, settings.kb_jsonl_path)
        print(f"Converted KB workbook to JSONL with {rows} rows")
    count = build_index_from_jsonl(settings.kb_jsonl_path, VectorStoreClient(settings))
    print(f"Built Chroma index with {count} answers")


if __name__ == "__main__":
    main()
