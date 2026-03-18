from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pandas as pd

from ..core.exceptions import AnalysisError

CANONICAL_COLUMNS = {
    "speaker": "Кто?",
    "ts": "Когда?",
    "user_id": "Идентификатор пользователя",
    "text": "Текст сообщения",
}


class SpreadsheetService:
    def read_workbook(self, workbook_bytes: bytes, sheet: str | None = None) -> pd.DataFrame:
        try:
            excel_file = pd.ExcelFile(BytesIO(workbook_bytes))
            sheet_name = sheet if sheet is not None else excel_file.sheet_names[0]
            return pd.read_excel(BytesIO(workbook_bytes), sheet_name=sheet_name)
        except Exception as error:
            raise AnalysisError("Failed to read uploaded workbook") from error

    def normalize_messages(self, df: pd.DataFrame) -> pd.DataFrame:
        missing = [column for column in CANONICAL_COLUMNS.values() if column not in df.columns]
        if missing:
            raise AnalysisError(f"Missing required columns: {', '.join(missing)}")

        out = df[list(CANONICAL_COLUMNS.values())].copy()
        out.columns = list(CANONICAL_COLUMNS.keys())
        out["speaker"] = (
            out["speaker"]
            .astype(str)
            .str.strip()
            .str.upper()
            .replace(
                {
                    "ПОЛЬЗОВАТЕЛЬ": "USER",
                    "USER": "USER",
                    "АГЕНТ": "ASSISTANT",
                    "ASSISTANT": "ASSISTANT",
                    "ASSIST": "ASSISTANT",
                    "БОТ": "ASSISTANT",
                }
            )
        )
        out["ts"] = pd.to_datetime(out["ts"], errors="coerce")
        out["user_id"] = out["user_id"].astype(str).str.strip()
        out["text"] = out["text"].fillna("").astype(str).str.strip()
        return out

    def to_excel_bytes(self, sheets: dict[str, pd.DataFrame]) -> bytes:
        output = BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            for sheet_name, frame in sheets.items():
                frame.to_excel(writer, sheet_name=sheet_name, index=False)
        return output.getvalue()
