from datetime import date
from typing import Literal

from pydantic import Field

from app.models.base import RequestModel

ConsultationStatus = Literal["scheduled", "completed", "cancelled"]


class ConsultationCreate(RequestModel):
    patient_id: int = Field(gt=0)
    doctor_name: str = Field(min_length=2, max_length=120)
    consultation_date: date
    reason: str = Field(min_length=3, max_length=1000)
    status: ConsultationStatus = "scheduled"


class ConsultationStatusUpdate(RequestModel):
    status: ConsultationStatus
