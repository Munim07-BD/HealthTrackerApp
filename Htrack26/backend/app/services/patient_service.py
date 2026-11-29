from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError, ConflictError, ensure_found
from app.entities import Consultation, MedicalReport, Patient, Prescription
from app.models.patient import PatientCreate
from app.repositories.base import Page
from app.repositories.patient_repository import PatientRepository
from app.repositories.record_repositories import (
    ConsultationRepository,
    MedicalReportRepository,
    PrescriptionRepository,
)
from app.repositories.session_repository import SessionRepository


@dataclass(frozen=True)
class MedicalHistory:
    reports: list[MedicalReport]
    consultations: list[Consultation]
    prescriptions: list[Prescription]


class PatientService:
    def __init__(self, db: Session):
        self.db = db
        self.patients = PatientRepository(db)

    def create(self, data: PatientCreate, password_hash: str | None = None) -> Patient:
        patient = Patient(**data.model_dump(exclude={"password"}), password_hash=password_hash)
        try:
            self.patients.add(patient)  # flush assigns the id used by the patient code
            patient.assign_patient_code()
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("This email address is already registered.")
        self.db.refresh(patient)
        return patient

    def require_active(self, patient_id: int) -> Patient:
        return ensure_found(self.patients.get_active(patient_id), "Active patient not found.")

    def page_active(self, limit: int, offset: int) -> Page[Patient]:
        return self.patients.page_active(limit, offset)

    def search(self, term: str, limit: int, offset: int) -> Page[Patient]:
        if not term:
            raise BadRequestError("Please enter a search term.")
        return self.patients.search_active(term, limit, offset)

    def update(self, patient_id: int, data: PatientCreate) -> Patient:
        patient = self.require_active(patient_id)
        for field, value in data.model_dump().items():
            setattr(patient, field, value)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("Another patient already uses this email.")
        self.db.refresh(patient)
        return patient

    def deactivate(self, patient_id: int) -> None:
        patient = self.require_active(patient_id)
        patient.is_active = False
        SessionRepository(self.db).delete_for_patient(patient_id)
        self.db.commit()

    def medical_history(self, patient_id: int) -> MedicalHistory:
        return MedicalHistory(
            reports=MedicalReportRepository(self.db).all_by_patient(patient_id),
            consultations=ConsultationRepository(self.db).all_by_patient(patient_id),
            prescriptions=PrescriptionRepository(self.db).all_by_patient(patient_id),
        )
