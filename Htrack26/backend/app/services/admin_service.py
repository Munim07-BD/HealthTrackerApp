"""Everything an admin manages: doctors, prescription access hours, patients and admins.

Every change is written to the admin audit log in the same commit as the change.
Admins manage accounts; they never see patients' medical content.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError, ForbiddenError, ensure_found
from app.entities.admin import REGISTRATION_PENDING, REGISTRATION_REJECTED
from app.core.security import utc_now
from app.entities import (
    AccessGrant,
    Admin,
    AdminAuditEntry,
    Consultation,
    DiagnosticResult,
    Doctor,
    DoctorNote,
    MedicalReport,
    Patient,
    Prescription,
)
from app.entities.access import KIND_REFERRAL, STATUS_ACTIVE
from app.entities.doctor import VERIFICATION_APPROVED, VERIFICATION_PENDING, VERIFICATION_REJECTED
from app.models.admin import AdminCreate, CurrentAdmin, ScheduleUpdate
from app.repositories.admin_repository import (
    AdminAuditRepository,
    AdminDoctorRepository,
    AdminPatientRepository,
    AdminRepository,
    AdminSessionRepository,
)
from app.repositories.base import Page
from app.repositories.doctor_repository import AccessGrantRepository
from app.repositories.session_repository import SessionRepository
from app.services.access_service import AccessResolver, doctor_display_name
from app.services.admin_auth_service import AdminAuthService
from app.services.prescription_access_service import PrescriptionAccessService, ResolvedSchedule

TARGET_DOCTOR = "doctor"
TARGET_PATIENT = "patient"
TARGET_ADMIN = "admin"
TARGET_SETTINGS = "settings"


@dataclass(frozen=True)
class DoctorRow:
    doctor: Doctor
    schedule: ResolvedSchedule


@dataclass(frozen=True)
class DoctorPage:
    page: Page[DoctorRow]
    counts: dict[str, int]


@dataclass(frozen=True)
class DoctorDetail:
    doctor: Doctor
    schedule: ResolvedSchedule
    default_schedule: ResolvedSchedule
    active_patients: int
    notes_written: int
    referrals_sent: int
    activity: list[AdminAuditEntry]


@dataclass(frozen=True)
class PatientPage:
    page: Page[Patient]
    counts: dict[str, int]


@dataclass(frozen=True)
class DoctorWithAccess:
    doctor: Doctor
    kind: str
    expires_at: datetime
    test_count: int


@dataclass(frozen=True)
class PatientDetail:
    patient: Patient
    record_counts: dict[str, int]
    doctors_with_access: list[DoctorWithAccess]
    activity: list[AdminAuditEntry]


@dataclass(frozen=True)
class AccessOverview:
    default: ResolvedSchedule
    doctors: list[DoctorRow]


@dataclass(frozen=True)
class Dashboard:
    doctor_counts: dict[str, int]
    patient_counts: dict[str, int]
    record_counts: dict[str, int]
    active_grants: int
    default_schedule: ResolvedSchedule
    custom_schedules: int
    doctors_open_now: int
    approved_doctors: int
    pending_doctors: list[Doctor]
    pending_admins: int
    recent_activity: list[AdminAuditEntry]


def _count(db: Session, entity, *where) -> int:
    return db.scalar(select(func.count()).select_from(entity).where(*where)) or 0


class _AdminServiceBase:
    def __init__(self, db: Session, admin: CurrentAdmin):
        self.db = db
        self.admin = admin
        self.audit = AdminAuditRepository(db)

    def _record(self, action: str, message: str, target_type: str | None = None, target_id: int | None = None):
        self.audit.record(self.admin.admin_id, self.admin.full_name, action, message, target_type, target_id)


# --- doctors and their prescription access ------------------------------------

class AdminDoctorService(_AdminServiceBase):
    def __init__(self, db: Session, admin: CurrentAdmin):
        super().__init__(db, admin)
        self.doctors = AdminDoctorRepository(db)
        self.grants = AccessGrantRepository(db)
        self.resolver = AccessResolver(db)
        self.hours = PrescriptionAccessService(db)

    # reading

    def search(self, status: str, term: str | None, limit: int, offset: int) -> DoctorPage:
        page = self.doctors.page(status, (term or "").strip() or None, limit, offset)
        rows = self._rows(page.items)
        return DoctorPage(Page(rows, page.total, page.limit, page.offset), self.doctors.counts())

    def detail(self, doctor_id: int) -> DoctorDetail:
        doctor = self._get(doctor_id)
        active_patients = {
            grant.patient_id
            for grant in self.grants.for_doctor(doctor.id)
            if grant.status == STATUS_ACTIVE and self.resolver.resolve(grant).is_active
        }
        return DoctorDetail(
            doctor=doctor,
            schedule=self.hours.resolve(doctor.id),
            default_schedule=self.hours.resolve_default(),
            active_patients=len(active_patients),
            notes_written=_count(self.db, DoctorNote, DoctorNote.doctor_id == doctor.id),
            referrals_sent=len(self.grants.created_by(doctor.id, KIND_REFERRAL)),
            activity=self.audit.page(20, 0, TARGET_DOCTOR, doctor.id).items,
        )

    def access_overview(self) -> AccessOverview:
        return AccessOverview(self.hours.resolve_default(), self._rows(self.doctors.approved_active()))

    def _rows(self, doctors: list[Doctor]) -> list[DoctorRow]:
        custom = self.hours.custom_rows([d.id for d in doctors])
        default = self.hours.default_row()
        now = utc_now()
        return [DoctorRow(d, PrescriptionAccessService.resolve_from(custom.get(d.id), default, now)) for d in doctors]

    # verification

    def approve(self, doctor_id: int, note: str | None) -> Doctor:
        doctor = self._get(doctor_id)
        if doctor.verification_status == VERIFICATION_APPROVED:
            raise BadRequestError(f"{doctor_display_name(doctor)} is already approved.")
        doctor.verification_status = VERIFICATION_APPROVED
        doctor.verified_at = utc_now()
        doctor.verification_note = note
        self._record(
            "doctor_approved",
            f"Approved {doctor_display_name(doctor)} ({doctor.specialty}, licence {doctor.licence_number})."
            + (f" Note: {note}" if note else ""),
            TARGET_DOCTOR, doctor.id,
        )
        return self._commit(doctor)

    def reject(self, doctor_id: int, note: str) -> Doctor:
        doctor = self._get(doctor_id)
        if doctor.verification_status == VERIFICATION_REJECTED:
            raise BadRequestError(f"{doctor_display_name(doctor)} is already rejected.")
        was_approved = doctor.verification_status == VERIFICATION_APPROVED
        doctor.verification_status = VERIFICATION_REJECTED
        doctor.verified_at = None
        doctor.verification_note = note
        self._record(
            "doctor_rejected",
            f"{'Withdrew the approval of' if was_approved else 'Rejected'} {doctor_display_name(doctor)}. "
            f"Reason: {note}",
            TARGET_DOCTOR, doctor.id,
        )
        return self._commit(doctor)

    def reset_to_pending(self, doctor_id: int) -> Doctor:
        doctor = self._get(doctor_id)
        if doctor.verification_status == VERIFICATION_PENDING:
            raise BadRequestError(f"{doctor_display_name(doctor)} is already waiting for review.")
        doctor.verification_status = VERIFICATION_PENDING
        doctor.verified_at = None
        doctor.verification_note = None
        self._record("doctor_review_reopened", f"Moved {doctor_display_name(doctor)} back to pending review.",
                     TARGET_DOCTOR, doctor.id)
        return self._commit(doctor)

    # account

    def suspend(self, doctor_id: int, note: str | None) -> Doctor:
        doctor = self._get(doctor_id)
        if not doctor.is_active:
            raise BadRequestError(f"{doctor_display_name(doctor)} is already suspended.")
        doctor.is_active = False
        doctor.verification_note = note
        self.doctors.delete_sessions(doctor.id)  # logged out everywhere, straight away
        self._record(
            "doctor_suspended",
            f"Suspended {doctor_display_name(doctor)}." + (f" Reason: {note}" if note else ""),
            TARGET_DOCTOR, doctor.id,
        )
        return self._commit(doctor)

    def reactivate(self, doctor_id: int, note: str | None) -> Doctor:
        doctor = self._get(doctor_id)
        if doctor.is_active:
            raise BadRequestError(f"{doctor_display_name(doctor)} is not suspended.")
        doctor.is_active = True
        doctor.verification_note = note
        self._record(
            "doctor_reactivated",
            f"Reactivated {doctor_display_name(doctor)}." + (f" Note: {note}" if note else ""),
            TARGET_DOCTOR, doctor.id,
        )
        return self._commit(doctor)

    # prescription access hours

    def set_hours(self, doctor_id: int, data: ScheduleUpdate) -> ResolvedSchedule:
        doctor = self._get(doctor_id)
        self.hours.set_custom(doctor.id, data, self.admin.admin_id)
        schedule = self.hours.resolve(doctor.id)
        self._record(
            "prescription_hours_set",
            f"Set prescription access for {doctor_display_name(doctor)}: {schedule.summary}.",
            TARGET_DOCTOR, doctor.id,
        )
        self.db.commit()
        return self.hours.resolve(doctor.id)

    def use_default_hours(self, doctor_id: int) -> ResolvedSchedule:
        doctor = self._get(doctor_id)
        if not self.hours.clear_custom(doctor.id):
            raise BadRequestError(f"{doctor_display_name(doctor)} already follows the default hours.")
        self._record(
            "prescription_hours_default",
            f"{doctor_display_name(doctor)} now follows the default prescription access hours.",
            TARGET_DOCTOR, doctor.id,
        )
        self.db.commit()
        return self.hours.resolve(doctor.id)

    def set_default_hours(self, data: ScheduleUpdate) -> ResolvedSchedule:
        self.hours.set_default(data, self.admin.admin_id)
        schedule = self.hours.resolve_default()
        self._record("default_hours_set", f"Set the default prescription access hours: {schedule.summary}.",
                     TARGET_SETTINGS)
        self.db.commit()
        return self.hours.resolve_default()

    def clear_default_hours(self) -> ResolvedSchedule:
        if not self.hours.clear_default():
            raise BadRequestError("There are no default hours to remove.")
        self._record(
            "default_hours_removed",
            "Removed the default prescription access hours. Doctors without their own hours "
            "can no longer open prescriptions.",
            TARGET_SETTINGS,
        )
        self.db.commit()
        return self.hours.resolve_default()

    # helpers

    def _get(self, doctor_id: int) -> Doctor:
        return ensure_found(self.doctors.get(doctor_id), "Doctor not found.")

    def _commit(self, doctor: Doctor) -> Doctor:
        self.db.commit()
        self.db.refresh(doctor)
        return doctor


# --- patients -------------------------------------------------------------------

class AdminPatientService(_AdminServiceBase):
    def __init__(self, db: Session, admin: CurrentAdmin):
        super().__init__(db, admin)
        self.patients = AdminPatientRepository(db)
        self.grants = AccessGrantRepository(db)
        self.resolver = AccessResolver(db)

    def search(self, status: str, term: str | None, limit: int, offset: int) -> PatientPage:
        return PatientPage(self.patients.page(status, (term or "").strip() or None, limit, offset), self.patients.counts())

    def detail(self, patient_id: int) -> PatientDetail:
        patient = self._get(patient_id)
        doctors: list[DoctorWithAccess] = []
        for grant in self.grants.all_by_patient(patient.id):
            effective = self.resolver.resolve(grant)
            doctor = self.db.get(Doctor, grant.doctor_id)
            if effective.is_active and doctor is not None:
                doctors.append(DoctorWithAccess(doctor, grant.kind, effective.expires_at, len(effective.test_names)))
        return PatientDetail(
            patient=patient,
            record_counts={
                "reports": _count(self.db, MedicalReport, MedicalReport.patient_id == patient.id),
                "consultations": _count(self.db, Consultation, Consultation.patient_id == patient.id),
                "prescriptions": _count(self.db, Prescription, Prescription.patient_id == patient.id),
                "test_results": _count(self.db, DiagnosticResult, DiagnosticResult.patient_id == patient.id),
            },
            doctors_with_access=doctors,
            activity=self.audit.page(20, 0, TARGET_PATIENT, patient.id).items,
        )

    def deactivate(self, patient_id: int, note: str | None) -> Patient:
        patient = self._get(patient_id)
        if not patient.is_active:
            raise BadRequestError(f"{patient.full_name} is already deactivated.")
        patient.is_active = False
        SessionRepository(self.db).delete_for_patient(patient.id)
        self._record(
            "patient_deactivated",
            f"Deactivated patient {patient.full_name} ({patient.patient_code})." + (f" Reason: {note}" if note else ""),
            TARGET_PATIENT, patient.id,
        )
        return self._commit(patient)

    def reactivate(self, patient_id: int, note: str | None) -> Patient:
        patient = self._get(patient_id)
        if patient.is_active:
            raise BadRequestError(f"{patient.full_name} is already active.")
        patient.is_active = True
        self._record(
            "patient_reactivated",
            f"Reactivated patient {patient.full_name} ({patient.patient_code})." + (f" Note: {note}" if note else ""),
            TARGET_PATIENT, patient.id,
        )
        return self._commit(patient)

    def _get(self, patient_id: int) -> Patient:
        return ensure_found(self.patients.get(patient_id), "Patient not found.")

    def _commit(self, patient: Patient) -> Patient:
        self.db.commit()
        self.db.refresh(patient)
        return patient


# --- admins ---------------------------------------------------------------------

class AdminAccountService(_AdminServiceBase):
    def __init__(self, db: Session, admin: CurrentAdmin):
        super().__init__(db, admin)
        self.admins = AdminRepository(db)
        self.sessions = AdminSessionRepository(db)

    def all(self) -> list[Admin]:
        can_review = self.can_review
        return [admin for admin in self.admins.all() if not admin.registration_status or can_review]

    @property
    def can_review(self) -> bool:
        return self.admin.admin_id == self.admins.first_id()

    def review(self, admin_id: int, approved: bool) -> Admin:
        if not self.can_review:
            raise ForbiddenError("Only the first admin can review registrations.")
        stmt = (
            update(Admin)
            .where(Admin.id == admin_id, Admin.registration_status == REGISTRATION_PENDING)
            .values(is_active=approved, registration_status=None if approved else REGISTRATION_REJECTED)
            .returning(Admin)
        )
        target = self.db.scalars(stmt).one_or_none()
        if target is None:
            raise BadRequestError("This registration is no longer pending.")
        decision = "approved" if approved else "rejected"
        self._record(f"admin_{decision}", f"{decision.capitalize()} admin registration for {target.email}.",
                     TARGET_ADMIN, target.id)
        return self._commit(target)

    def create(self, data: AdminCreate) -> Admin:
        if not self.can_review:
            raise ForbiddenError("Only the first admin can add admin accounts.")
        return AdminAuthService(self.db).create(data, created_by=self.admin.full_name, created_by_id=self.admin.admin_id)

    def deactivate(self, admin_id: int) -> Admin:
        target = self._get(admin_id)
        if target.id == self.admin.admin_id:
            raise BadRequestError("You cannot deactivate your own account.")
        if target.id == self.admins.first_id():
            raise ForbiddenError("The first admin must stay active to review registrations.")
        if not target.is_active:
            raise BadRequestError(f"{target.full_name} is already deactivated.")
        if self.admins.count_active() <= 1:
            raise BadRequestError("At least one admin must stay active.")
        target.is_active = False
        self.sessions.delete_for_admin(target.id)
        self._record("admin_deactivated", f"Deactivated admin {target.full_name} <{target.email}>.",
                     TARGET_ADMIN, target.id)
        return self._commit(target)

    def reactivate(self, admin_id: int) -> Admin:
        target = self._get(admin_id)
        if target.registration_status:
            raise ForbiddenError("This account requires a registration review.")
        if target.is_active:
            raise BadRequestError(f"{target.full_name} is already active.")
        target.is_active = True
        self._record("admin_reactivated", f"Reactivated admin {target.full_name} <{target.email}>.",
                     TARGET_ADMIN, target.id)
        return self._commit(target)

    def _get(self, admin_id: int) -> Admin:
        return ensure_found(self.admins.get(admin_id), "Admin not found.")

    def _commit(self, admin: Admin) -> Admin:
        self.db.commit()
        self.db.refresh(admin)
        return admin


# --- dashboard and activity -----------------------------------------------------

class AdminOverviewService(_AdminServiceBase):
    def dashboard(self) -> Dashboard:
        doctors = AdminDoctorRepository(self.db)
        hours = PrescriptionAccessService(self.db)
        resolver = AccessResolver(self.db)
        now = utc_now()

        approved = doctors.approved_active()
        custom = hours.custom_rows([d.id for d in approved])
        default_row = hours.default_row()
        open_now = sum(
            1 for d in approved if PrescriptionAccessService.resolve_from(custom.get(d.id), default_row, now).open_now
        )
        maybe_active = self.db.scalars(
            select(AccessGrant).where(AccessGrant.status == STATUS_ACTIVE, AccessGrant.expires_at > now)
        )
        pending = doctors.page(VERIFICATION_PENDING, None, 5, 0).items
        admins = AdminRepository(self.db)

        return Dashboard(
            doctor_counts=doctors.counts(),
            patient_counts=AdminPatientRepository(self.db).counts(),
            record_counts={
                "prescriptions": _count(self.db, Prescription),
                "reports": _count(self.db, MedicalReport),
                "consultations": _count(self.db, Consultation),
                "test_results": _count(self.db, DiagnosticResult),
            },
            active_grants=sum(1 for grant in maybe_active if resolver.resolve(grant).is_active),
            default_schedule=hours.resolve_default(now),
            custom_schedules=hours.schedules.custom_count(),
            doctors_open_now=open_now,
            approved_doctors=len(approved),
            pending_doctors=pending,
            pending_admins=admins.count_pending() if self.admin.admin_id == admins.first_id() else 0,
            recent_activity=self.audit.page(8, 0).items,
        )

    def activity(self, limit: int, offset: int, target_type: str | None) -> Page[AdminAuditEntry]:
        return self.audit.page(limit, offset, target_type)
