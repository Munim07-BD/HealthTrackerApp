from datetime import date

from pydantic import Field

from app.models.base import RequestModel


class DiagnosticResultCreate(RequestModel):
    test_name: str = Field(min_length=1, max_length=100)
    value: float = Field(allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=40)
    test_date: date
    report_id: int | None = None
