from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Assistant Log Analyzer"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    use_llm: bool = False
    min_meaningful_chars: int = 5
    thread_gap_minutes: int = 10
    enable_topic_classification: bool = False
    enable_correctness_check: bool = False

    llm_api_url: str = "http://your-llm-host:port/v1/chat/completions"
    llm_api_key: str = ""
    llm_model: str = "your-chat-model"
    llm_timeout_seconds: float = 60.0

    kb_xlsx_path: str = ""
    kb_jsonl_path: str = "data/knowledge_base/kb.jsonl"
    chroma_persist_dir: str = "indexes/chroma_db"
    chroma_collection: str = "kb_answers"
    chroma_embedding_model: str = "paraphrase-multilingual-mpnet-base-v2"
    rag_top_k: int = 5
    rag_limit: int = 8


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
