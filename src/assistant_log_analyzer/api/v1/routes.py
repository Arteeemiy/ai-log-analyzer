import logging

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import Response

from ...core.dependencies import get_log_analysis_service
from ...services.log_analysis_service import LogAnalysisService

logger = logging.getLogger(__name__)
router = APIRouter(tags=["log-analysis"])


@router.post("/logs/analyze", summary="Analyze support logs and return XLSX report")
async def analyze_logs(
    file: UploadFile = File(..., description="Input XLSX with support logs"),
    sheet: str | None = Query(default=None, description="Optional sheet name; first sheet is used by default"),
    log_analysis_service: LogAnalysisService = Depends(get_log_analysis_service),
) -> Response:
    workbook_bytes = await file.read()
    logger.info("Received log analysis request for file: %s", file.filename)
    report_bytes = log_analysis_service.analyze(workbook_bytes, sheet=sheet)
    headers = {"Content-Disposition": 'attachment; filename="analysis_report.xlsx"'}
    return Response(
        content=report_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )
