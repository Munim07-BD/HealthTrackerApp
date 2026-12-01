from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import (
    as_utc,
    generate_token,
    hash_password,
    hash_token,
    utc_now,
    verify_password,
)
from app.entities import Doctor, DoctorSession
from app.entities.doctor import VERIFICATION_APPROVED, VERIFICATION_PENDING
from app.models.doctor import CurrentDoctor, DoctorAccountCreate, DoctorLogin
from app.repositories.admin_repository import AdminAuditRepository
from app.repositories.doctor_repository import DoctorRepository, DoctorSessionRepository
from app.services.admin_auth_service import CLI_ACTOR


@dataclass(frozen=True)
class DoctorLoginResult:
    access_token: str
    expires_at: datetime
    doctor: Doctor


class DoctorAuthService:
    def __init__(self, db: Session):
        self.db = db
        self.doctors = DoctorRepository(db)
        self.sessions = DoctorSessionRepository(db)

    def register(self, data: DoctorAccountCreate) -> Doctor:
        doctor = Doctor(
            **data.model_dump(exclude={"password"}),
            password_hash=hash_password(data.password),
            verification_status=VERIFICATION_PENDING,
        )
        try:
            return self.doctors.save(doctor)
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("A doctor account with this email already exists.")

    def login(self, data: DoctorLogin) -> DoctorLoginResult:
        # Pending and rejected doctors may log in: the app shows them their status.
        doctor = self.doctors.get_by_email(data.email)
        if not (doctor and verify_password(data.password, doctor.password_hash)):
            raise UnauthorizedError("Invalid email or password.")
        if not doctor.is_active:
            reason = f" Reason: {doctor.verification_note}" if doctor.verification_note else ""
            raise ForbiddenError(f"This doctor account has been suspended by an admin.{reason}")

        token = generate_token()
        expires_at = utc_now() + timedelta(days=settings.session_days)
        self.sessions.save(
            DoctorSession(doctor_id=doctor.id, token_hash=hash_token(token), expires_at=expires_at)
        )
        return DoctorLoginResult(access_token=token, expires_at=expires_at, doctor=doctor)

    def authenticate(self, token: str) -> CurrentDoctor:
        found = self.sessions.get_with_active_doctor(hash_token(token))
        if found is None:
            raise UnauthorizedError("Invalid login session.")

        session, doctor = found
        expires_at = as_utc(session.expires_at)
        if expires_at <= utc_now():
            raise UnauthorizedError("Session expired. Please log in again.")

        return CurrentDoctor(
            doctor_id=doctor.id,
            expires_at=expires_at,
            full_name=doctor.full_name,
            email=doctor.email,
            phone=doctor.phone,
            specialty=doctor.specialty,
            licence_number=doctor.licence_number,
            verification_status=doctor.verification_status,
            verification_note=doctor.verification_note,
        )

    def logout(self, token: str) -> None:
        if self.sessions.delete_by_token_hash(hash_token(token)) == 0:
            raise UnauthorizedError("Invalid or expired session.")
        self.db.commit()

    # --- admin (used by app.cli; the admin portal uses AdminDoctorService) ---

    def set_verification(self, email: str, status: str, note: str | None = None) -> Doctor:
        doctor = self.doctors.get_by_email(email.strip().lower())
        if doctor is None:
            raise NotFoundError(f"No doctor account with email {email}.")
        doctor.verification_status = status
        doctor.verified_at = utc_now() if status == VERIFICATION_APPROVED else None
        doctor.verification_note = note
        AdminAuditRepository(self.db).record(
            None, CLI_ACTOR, f"doctor_{status}",
            f"Set {doctor.full_name} to {status} from the command line." + (f" Note: {note}" if note else ""),
            "doctor", doctor.id,
        )
        self.db.commit()
        return doctor
