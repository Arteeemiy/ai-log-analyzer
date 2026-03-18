from pydantic import BaseModel


class AnalysisOptions(BaseModel):
    sheet: str | None = None
