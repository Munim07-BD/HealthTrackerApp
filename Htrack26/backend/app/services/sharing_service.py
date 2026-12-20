"""The patient's side of doctor access: share, revoke, approve referrals, read the log."""

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError, ensure_found
from app.core.security import utc_now
from app.entities import AccessGrant, AccessLogEntry, Doctor, Patient
from app.entities.access import (
    KIND_DIRECT,
    KIND_REFERRAL,
    STATUS_ACTIVE,
    STATUS_DECLINED,
    STATUS_PENDING,
    STATUS_REVOKED,
)
from app.models.doctor import GrantCreate
from app.repositories.base import Page
from app.repositories.doctor_repository import (
    AccessGrantRepository,
    AccessLogRepository,
    DoctorRepository,
)
from app.repositories.record_repositories import DiagnosticResultRepository
from app.services.access_service import AccessResolver, GrantInfo, doctor_display_name
from app.entities.notification import KIND_REFERRAL as NOTE_REFERRAL, KIND_SHARED as NOTE_SHARED
from app.services.notification_service import NotificationService
from app.services.patient_service import PatientService


@dataclass(frozen=True)
class SharingOverview:
    available_tests: list[str]
    grants: list[GrantInfo]


def _format_date(value) -> str:
    return value.strftime("%d %b %Y")


def _patient_label(patient: Patient | None) -> str:
    if patient is None:
        return "A patient"
    return f"{patient.full_name} ({patient.patient_code})" if patient.patient_code else patient.full_name


class SharingService:
    def __init__(self, db: Session):
        self.db = db
        self.grants = AccessGrantRepository(db)
        self.log = AccessLogRepository(db)
        self.doctors = DoctorRepository(db)
        self.results = DiagnosticResultRepository(db)
        self.resolver = AccessResolver(db)
        self.patients = PatientService(db)
        self.notifications = NotificationService(db)

    # --- reading ------------------------------------------------------------

    def search_doctors(self, term: str | None, specialty: str | None) -> list[Doctor]:
        return self.doctors.search_verified(term, specialty)

    def overview(self, patient_id: int) -> SharingOverview:
        self.patients.require_active(patient_id)
        return SharingOverview(
            available_tests=self.results.test_names(patient_id),
            grants=[self.resolver.describe(g) for g in self.grants.all_by_patient(patient_id)],
        )

    def access_log(self, patient_id: int, limit: int, offset: int) -> Page[AccessLogEntry]:
        return self.log.page_by_patient(patient_id, limit, offset)

    # --- changing -----------------------------------------------------------

    def share(self, patient_id: int, data: GrantCreate) -> GrantInfo:
        self.patients.require_active(patient_id)
        doctor = ensure_found(self.doctors.get_verified(data.doctor_id), "Verified doctor not found.")

        available = set(self.results.test_names(patient_id))
        if not available:
            raise BadRequestError("Add some test results before sharing them with a doctor.")
        unknown = [name for name in data.test_names if name not in available]
        if unknown:
            raise BadRequestError(f"You have no results for: {', '.join(unknown)}.")

        expires_at = utc_now() + timedelta(days=data.duration_days)
        # Re-sharing with the same doctor updates the existing grant, so any
        # colleagues or referrals that came through it carry on with the new terms.
        grant = next(
            (
                g
                for g in self.grants.for_patient_and_doctor(patient_id, doctor.id, KIND_DIRECT)
                if self.resolver.resolve(g).is_active
            ),
            None,
        )
        if grant is None:
            grant = AccessGrant(patient_id=patient_id, doctor_id=doctor.id, kind=KIND_DIRECT)
            self.db.add(grant)
        grant.status = STATUS_ACTIVE
        grant.test_names = data.test_names
        grant.expires_at = expires_at
        grant.ended_at = None

        days = "24 hours" if data.duration_days == 1 else f"{data.duration_days} days"
        self.log.record(
            patient_id,
            "patient",
            f"You shared {', '.join(data.test_names)} with {doctor_display_name(doctor)} for {days}.",
        )
        self.notifications.notify_doctor(
            doctor.id, NOTE_SHARED, "New shared data",
            f"{_patient_label(self.db.get(Patient, patient_id))} shared {', '.join(data.test_names)} "
            f"with you until {_format_date(expires_at)}.",
            f"/doctor/patients/{patient_id}",
        )
        self.db.commit()
        self.db.refresh(grant)
        return self.resolver.describe(grant)

    def revoke(self, patient_id: int, grant_id: int) -> GrantInfo:
        grant = self._own_grant(patient_id, grant_id)
        if grant.status not in (STATUS_ACTIVE, STATUS_PENDING):
            raise BadRequestError("This access has already ended.")
        grant.status = STATUS_REVOKED
        grant.ended_at = utc_now()
        self.log.record(
            patient_id,
            "patient",
            f"You ended access for {doctor_display_name(self.db.get(Doctor, grant.doctor_id))}.",
        )
        self.db.commit()
        return self.resolver.describe(grant)

    def approve_referral(self, patient_id: int, grant_id: int) -> GrantInfo:
        grant = self._pending_referral(patient_id, grant_id)
        parent = self.db.get(AccessGrant, grant.parent_grant_id) if grant.parent_grant_id else None
        parent_effective = self.resolver.resolve(parent) if parent else None
        if parent_effective is None or not parent_effective.is_active:
            raise BadRequestError("The referring doctor no longer has access, so this referral cannot start.")

        grant.status = STATUS_ACTIVE
        grant.test_names = parent_effective.test_names
        grant.expires_at = parent_effective.expires_at
        doctor = self.db.get(Doctor, grant.doctor_id)
        self.log.record(
            patient_id,
            "patient",
            f"You approved a referral to {doctor_display_name(doctor)} until "
            f"{_format_date(parent_effective.expires_at)}.",
        )
        patient = _patient_label(self.db.get(Patient, patient_id))
        self.notifications.notify_doctor(
            doctor.id, NOTE_REFERRAL, "Referral approved",
            f"{patient} approved a referral to you. You can see {', '.join(grant.test_names)} "
            f"until {_format_date(parent_effective.expires_at)}.",
            f"/doctor/patients/{patient_id}",
        )
        if grant.added_by_doctor_id:
            self.notifications.notify_doctor(
                grant.added_by_doctor_id, NOTE_REFERRAL, "Referral approved",
                f"{patient} approved your referral to {doctor_display_name(doctor)}.",
                "/doctor/referrals",
            )
        self.db.commit()
        return self.resolver.describe(grant)

    def decline_referral(self, patient_id: int, grant_id: int) -> GrantInfo:
        grant = self._pending_referral(patient_id, grant_id)
        grant.status = STATUS_DECLINED
        grant.ended_at = utc_now()
        self.log.record(
            patient_id,
            "patient",
            f"You declined a referral to {doctor_display_name(self.db.get(Doctor, grant.doctor_id))}.",
        )
        if grant.added_by_doctor_id:
            self.notifications.notify_doctor(
                grant.added_by_doctor_id, NOTE_REFERRAL, "Referral declined",
                f"{_patient_label(self.db.get(Patient, patient_id))} declined your referral to "
                f"{doctor_display_name(self.db.get(Doctor, grant.doctor_id))}.",
                "/doctor/referrals",
            )
        self.db.commit()
        return self.resolver.describe(grant)

    # --- helpers ------------------------------------------------------------

    def _own_grant(self, patient_id: int, grant_id: int) -> AccessGrant:
        return ensure_found(self.grants.get_for_patient(grant_id, patient_id), "Access grant not found.")

    def _pending_referral(self, patient_id: int, grant_id: int) -> AccessGrant:
        grant = self._own_grant(patient_id, grant_id)
        if grant.kind != KIND_REFERRAL or self.resolver.resolve(grant).status != STATUS_PENDING:
            raise BadRequestError("This referral is no longer waiting for your approval.")
        return grant
