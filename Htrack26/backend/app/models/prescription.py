from datetime import date

from pydantic import Field

from app.models.base import RequestModel


class PrescriptionCreate(RequestModel):
    patient_id: int = Field(gt=0)
    consultation_id: int = Field(gt=0)
    doctor_name: str = Field(min_length=2, max_length=120)
    prescription_details: str = Field(min_length=3, max_length=5000)
    prescribed_date: date
