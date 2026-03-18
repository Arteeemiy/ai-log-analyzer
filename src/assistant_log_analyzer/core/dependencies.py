from functools import lru_cache

from ..clients.chat_client import ChatClient
from ..clients.vector_store_client import VectorStoreClient
from ..config import get_settings
from ..services.kb_service import convert_kb_xlsx_to_jsonl
from ..services.log_analysis_service import LogAnalysisService
from ..services.quality_service import QualityService
from ..services.retrieval_service import RetrievalService
from ..services.session_service import SessionService
from ..services.spreadsheet_service import SpreadsheetService


@lru_cache(maxsize=1)
def get_log_analysis_service() -> LogAnalysisService:
    settings = get_settings()
    chat_client = ChatClient(settings) if settings.use_llm else None
    quality_service = QualityService(settings=settings, chat_client=chat_client)
    retrieval_service = None
    if settings.enable_correctness_check:
        retrieval_service = RetrievalService(VectorStoreClient(settings))
    return LogAnalysisService(
        settings=settings,
        spreadsheet_service=SpreadsheetService(),
        session_service=SessionService(),
        quality_service=quality_service,
        retrieval_service=retrieval_service,
    )
