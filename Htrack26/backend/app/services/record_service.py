from typing import ClassVar

from sqlalchemy.orm import Session

from app.repositories.base import BaseRepository, Page
from app.services.patient_service import PatientService


class PatientRecordService:
    """Shared behaviour for services that manage records owned by a patient."""

    repository_cls: ClassVar[type[BaseRepository]]

    def __init__(self, db: Session):
        self.db = db
        self.records = self.repository_cls(db)
        self.patients = PatientService(db)

    def page_for_patient(self, patient_id: int, limit: int, offset: int) -> Page:
        self.patients.require_active(patient_id)
        return self.records.page_by_patient(patient_id, limit, offset)
