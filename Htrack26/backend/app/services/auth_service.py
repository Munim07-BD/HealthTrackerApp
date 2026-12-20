from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import (
    as_utc,
    generate_token,
    hash_password,
    hash_token,
    utc_now,
    verify_password,
)
from app.entities import Patient, PatientSession
from app.models.auth import CurrentPatient
from app.models.patient import PatientAccountCreate, PatientLogin
from app.repositories.patient_repository import PatientRepository
from app.repositories.session_repository import SessionRepository
from app.services.patient_service import PatientService


@dataclass(frozen=True)
class LoginResult:
    access_token: str
    expires_at: datetime | None
    patient: Patient


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.patients = PatientRepository(db)
        self.sessions = SessionRepository(db)

    def register(self, data: PatientAccountCreate) -> Patient:
        return PatientService(self.db).create(data, password_hash=hash_password(data.password))

    def login(self, data: PatientLogin) -> LoginResult:
        patient = self.patients.get_by_code(data.patient_code)
        if not self._can_log_in(patient, data.password):
            raise UnauthorizedError("Invalid Patient ID or password.")
        if not patient.is_active:
            raise ForbiddenError("This patient account has been deactivated. Contact the Htrack26 team for help.")

        token = generate_token()
        # Logins never expire: they last until log out, a password change or deactivation.
        self.sessions.save(
            PatientSession(patient_id=patient.id, token_hash=hash_token(token), expires_at=None)
        )
        return LoginResult(access_token=token, expires_at=None, patient=patient)

    def authenticate(self, token: str) -> CurrentPatient:
        found = self.sessions.get_with_active_patient(hash_token(token))
        if found is None:
            raise UnauthorizedError("Invalid login session.")

        session, patient = found
        # Sessions from before logins became permanent may still carry a date.
        expires_at = as_utc(session.expires_at) if session.expires_at is not None else None
        if expires_at is not None and expires_at <= utc_now():
            raise UnauthorizedError("Session expired. Please log in again.")

        return CurrentPatient(
            patient_id=patient.id,
            expires_at=expires_at,
            patient_code=patient.patient_code,
            full_name=patient.full_name,
            email=patient.email,
            phone=patient.phone,
            date_of_birth=patient.date_of_birth,
        )

    def logout(self, token: str) -> None:
        if self.sessions.delete_by_token_hash(hash_token(token)) == 0:
            raise UnauthorizedError("Invalid or expired session.")
        self.db.commit()

    @staticmethod
    def _can_log_in(patient: Patient | None, password: str) -> bool:
        return bool(
            patient
            and patient.password_hash
            and verify_password(password, patient.password_hash)
        )
