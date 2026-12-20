"""The doctor's side: patients shared with them, test graphs, notes, prescriptions,
colleagues and referrals.

Every method checks access through AccessResolver, and every look at patient
data is written to that patient's access log.
"""

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, ensure_found
from app.core.security import utc_now
from app.entities import AccessGrant, DiagnosticResult, Doctor, DoctorNote, MedicalReport, Patient, Prescription
from app.entities.access import KIND_COLLEAGUE, KIND_REFERRAL, STATUS_ACTIVE, STATUS_PENDING
from app.models.doctor import CurrentDoctor, NoteCreate, ReferralCreate
from app.repositories.doctor_repository import (
    AccessGrantRepository,
    AccessLogRepository,
    DoctorNoteRepository,
    DoctorRepository,
)
from app.repositories.base import Page
from app.repositories.patient_repository import PatientRepository
from app.repositories.record_repositories import (
    DiagnosticResultRepository,
    MedicalReportRepository,
    PrescriptionRepository,
)
from app.entities.notification import KIND_CARE_TEAM, KIND_REFERRAL as NOTE_REFERRAL
from app.services.notification_service import NotificationService
from app.services.access_service import (
    AccessResolver,
    DoctorAccess,
    EffectiveGrant,
    GrantInfo,
    doctor_display_name,
)
from app.services.prescription_access_service import (
    PRESCRIPTIONS,
    REPORTS,
    PrescriptionAccessService,
    ResolvedSchedule,
)
from app.services.report_service import ReportService
from app.services.trend_analysis import TrendResult, analyze_results

ENDING_SOON = timedelta(days=2)

FLAG_TREND = "Trend"
FLAG_ENDING = "Ending"
FLAG_STABLE = "Stable"


@dataclass(frozen=True)
class TestSummary:
    test_name: str
    results: list[DiagnosticResult]
    trend: TrendResult

    @property
    def latest(self) -> DiagnosticResult | None:
        return self.results[-1] if self.results else None


@dataclass(frozen=True)
class PatientCard:
    patient: Patient
    access: DoctorAccess
    flag: str


@dataclass(frozen=True)
class PatientOverview:
    patient: Patient
    access: DoctorAccess
    tests: list[TestSummary]
    care_team: list[Doctor]
    prescription_access: ResolvedSchedule


@dataclass(frozen=True)
class PatientPrescriptions:
    patient: Patient
    page: Page[Prescription]
    prescription_access: ResolvedSchedule


@dataclass(frozen=True)
class PatientReports:
    patient: Patient
    page: Page[MedicalReport]
    access: ResolvedSchedule


@dataclass(frozen=True)
class TestDetail:
    patient: Patient
    access: DoctorAccess
    summary: TestSummary
    notes: list[DoctorNote]


class DoctorPortalService:
    def __init__(self, db: Session, doctor: CurrentDoctor):
        self.db = db
        self.doctor = doctor
        self.grants = AccessGrantRepository(db)
        self.doctors = DoctorRepository(db)
        self.patients = PatientRepository(db)
        self.results = DiagnosticResultRepository(db)
        self.notes = DoctorNoteRepository(db)
        self.log = AccessLogRepository(db)
        self.resolver = AccessResolver(db)
        self.hours = PrescriptionAccessService(db)
        self.notifications = NotificationService(db)

    @property
    def _me(self) -> str:
        return doctor_display_name(self.db.get(Doctor, self.doctor.doctor_id))

    # --- patients -----------------------------------------------------------

    def patient_cards(self, term: str | None = None) -> list[PatientCard]:
        by_patient: dict[int, list[AccessGrant]] = {}
        for grant in self.grants.for_doctor(self.doctor.doctor_id):
            if grant.status == STATUS_ACTIVE:
                by_patient.setdefault(grant.patient_id, []).append(grant)

        needle = (term or "").strip().lower()
        cards = []
        for patient_id, grants in by_patient.items():
            access = AccessResolver.combine([self.resolver.resolve(g) for g in grants])
            patient = self.patients.get_active(patient_id)
            if access is None or patient is None:
                continue
            if needle and needle not in patient.full_name.lower() and needle not in (patient.patient_code or "").lower():
                continue
            cards.append(PatientCard(patient, access, self._flag(patient_id, access)))
        cards.sort(key=lambda card: card.access.expires_at)
        return cards

    def overview(self, patient_id: int) -> PatientOverview:
        patient, access = self._require_access(patient_id)
        tests = [self._summary(patient_id, name) for name in access.test_names]
        self.log.record(patient_id, "doctor", f"{self._me} opened your shared data.")
        self.db.commit()
        return PatientOverview(
            patient, access, tests, self._care_team(patient_id), self.hours.resolve(self.doctor.doctor_id)
        )

    def test_detail(self, patient_id: int, test_name: str) -> TestDetail:
        patient, access = self._require_access(patient_id)
        if test_name not in access.test_names:
            raise ForbiddenError("This test is not shared with you.")
        summary = self._summary(patient_id, test_name)
        self.log.record(patient_id, "doctor", f"{self._me} viewed your {test_name} results.")
        self.db.commit()
        notes = self.notes.for_test(self.doctor.doctor_id, patient_id, test_name)
        return TestDetail(patient, access, summary, notes)

    def add_note(self, patient_id: int, data: NoteCreate) -> DoctorNote:
        _, access = self._require_access(patient_id)
        if data.test_name not in access.test_names:
            raise ForbiddenError("This test is not shared with you.")
        return self.notes.save(
            DoctorNote(
                doctor_id=self.doctor.doctor_id,
                patient_id=patient_id,
                test_name=data.test_name,
                note=data.note,
            )
        )

    def delete_note(self, note_id: int) -> None:
        """Delete one of this doctor's own notes. Other doctors' notes look like missing ones."""
        note = self.notes.get(note_id)
        if note is not None and note.doctor_id != self.doctor.doctor_id:
            note = None
        self.db.delete(ensure_found(note, "This note was not found."))
        self.db.commit()

    # --- prescriptions (only inside the hours an admin set) -------------------

    def prescription_access(self) -> ResolvedSchedule:
        return self.hours.resolve(self.doctor.doctor_id)

    def prescriptions(self, patient_id: int, limit: int, offset: int) -> PatientPrescriptions:
        """A patient's saved prescriptions: needs the patient's active grant AND open hours."""
        patient, _ = self._require_access(patient_id)
        schedule = self._open_hours(PRESCRIPTIONS)
        page = PrescriptionRepository(self.db).page_by_patient(patient_id, limit, offset)
        self.log.record(patient_id, "doctor", f"{self._me} viewed your prescriptions.")
        self.db.commit()
        return PatientPrescriptions(patient, page, schedule)

    # --- medical reports (only if an admin allowed them, inside the same hours) --

    def _open_hours(self, kind: str) -> ResolvedSchedule:
        schedule = self.hours.resolve(self.doctor.doctor_id)
        if not schedule.open_for(kind):
            raise ForbiddenError(schedule.closed_message_for(kind))
        return schedule

    def reports(self, patient_id: int, limit: int, offset: int) -> PatientReports:
        """A patient's uploaded reports: needs the patient's active grant, report access AND open hours."""
        patient, _ = self._require_access(patient_id)
        schedule = self._open_hours(REPORTS)
        page = MedicalReportRepository(self.db).page_by_patient(patient_id, limit, offset)
        self.log.record(patient_id, "doctor", f"{self._me} viewed the list of your medical reports.")
        self.db.commit()
        return PatientReports(patient, page, schedule)

    def report_file(self, patient_id: int, report_id: int) -> tuple[MedicalReport, bytes]:
        self._require_access(patient_id)
        self._open_hours(REPORTS)
        reports = ReportService(self.db)
        report = reports.get_owned(patient_id, report_id)
        content = reports.read_content(report)
        self.log.record(patient_id, "doctor", f"{self._me} opened your report {report.original_filename}.")
        self.db.commit()
        return report, content

    # --- colleagues and referrals -------------------------------------------

    def search_colleagues(self, term: str | None, specialty: str | None) -> list[Doctor]:
        return self.doctors.search_verified(term, specialty, exclude_id=self.doctor.doctor_id)

    def add_colleague(self, patient_id: int, colleague_id: int) -> GrantInfo:
        _, access = self._require_access(patient_id)
        colleague = self._other_verified_doctor(colleague_id)
        self._ensure_no_access(patient_id, colleague, also_pending=False)

        parent = access.best_grant()
        grant = self._child_grant(patient_id, colleague, parent, KIND_COLLEAGUE, STATUS_ACTIVE)
        self.log.record(
            patient_id,
            "doctor",
            f"{self._me} added {doctor_display_name(colleague)} to your care team. They see the same "
            f"tests ({', '.join(parent.test_names)}) until {parent.expires_at:%d %b %Y}. "
            "You can end their access at any time.",
        )
        self.notifications.notify_patient(
            patient_id, KIND_CARE_TEAM, "New doctor in your care team",
            f"{self._me} added {doctor_display_name(colleague)} to your care team. "
            "You can end their access at any time.",
            "/sharing",
        )
        self.notifications.notify_doctor(
            colleague.id, KIND_CARE_TEAM, "Added to a care team",
            f"{self._me} added you to a patient's care team ({', '.join(parent.test_names)}).",
            f"/doctor/patients/{patient_id}",
        )
        self.db.commit()
        return self.resolver.describe(grant)

    def refer(self, patient_id: int, data: ReferralCreate) -> GrantInfo:
        _, access = self._require_access(patient_id)
        colleague = self._other_verified_doctor(data.doctor_id)
        self._ensure_no_access(patient_id, colleague, also_pending=True)

        parent = access.best_grant()
        grant = self._child_grant(
            patient_id, colleague, parent, KIND_REFERRAL, STATUS_PENDING, reason=data.reason
        )
        self.log.record(
            patient_id,
            "doctor",
            f"{self._me} asked to refer you to {doctor_display_name(colleague)}. "
            "Nothing is shared until you approve.",
        )
        self.notifications.notify_patient(
            patient_id, NOTE_REFERRAL, "Referral needs your approval",
            f"{self._me} suggests {doctor_display_name(colleague)} ({colleague.specialty}). "
            "Nothing is shared until you approve.",
            "/sharing",
        )
        self.db.commit()
        return self.resolver.describe(grant)

    def referrals_sent(self) -> list[GrantInfo]:
        return [self.resolver.describe(g) for g in self.grants.created_by(self.doctor.doctor_id, KIND_REFERRAL)]

    # --- helpers ------------------------------------------------------------

    def _require_access(self, patient_id: int) -> tuple[Patient, DoctorAccess]:
        patient = self.patients.get_active(patient_id)
        grants = self.grants.for_doctor(self.doctor.doctor_id, patient_id)
        access = AccessResolver.combine([self.resolver.resolve(g) for g in grants])
        if patient is None or access is None:
            raise ForbiddenError("You do not have active access to this patient.")
        return patient, access

    def _summary(self, patient_id: int, test_name: str) -> TestSummary:
        results = self.results.for_test(patient_id, test_name)
        if results:
            latest_unit = results[-1].unit.casefold()
            results = [result for result in results if result.unit.casefold() == latest_unit]
        return TestSummary(test_name, results, analyze_results(results))

    def _flag(self, patient_id: int, access: DoctorAccess) -> str:
        if any(self._summary(patient_id, name).trend.is_concerning for name in access.test_names):
            return FLAG_TREND
        if access.expires_at - utc_now() <= ENDING_SOON:
            return FLAG_ENDING
        return FLAG_STABLE

    def _care_team(self, patient_id: int) -> list[Doctor]:
        team: dict[int, Doctor] = {}
        for grant in self.grants.all_by_patient(patient_id):
            if grant.doctor_id == self.doctor.doctor_id or grant.doctor_id in team:
                continue
            if self.resolver.resolve(grant).is_active:
                doctor = self.db.get(Doctor, grant.doctor_id)
                if doctor is not None:
                    team[doctor.id] = doctor
        return list(team.values())

    def _other_verified_doctor(self, doctor_id: int) -> Doctor:
        if doctor_id == self.doctor.doctor_id:
            raise BadRequestError("Choose another doctor.")
        return ensure_found(self.doctors.get_verified(doctor_id), "Verified doctor not found.")

    def _ensure_no_access(self, patient_id: int, colleague: Doctor, *, also_pending: bool) -> None:
        for grant in self.grants.for_doctor(colleague.id, patient_id):
            status = self.resolver.resolve(grant).status
            if status == STATUS_ACTIVE:
                raise ConflictError(f"{doctor_display_name(colleague)} already has access to this patient.")
            if also_pending and status == STATUS_PENDING:
                raise ConflictError(f"A referral to {doctor_display_name(colleague)} is already waiting.")

    def _child_grant(
        self,
        patient_id: int,
        colleague: Doctor,
        parent: EffectiveGrant,
        kind: str,
        status: str,
        reason: str | None = None,
    ) -> AccessGrant:
        grant = AccessGrant(
            patient_id=patient_id,
            doctor_id=colleague.id,
            kind=kind,
            status=status,
            test_names=list(parent.test_names),
            expires_at=parent.expires_at,
            parent_grant_id=parent.grant.id,
            added_by_doctor_id=self.doctor.doctor_id,
            reason=reason,
        )
        self.db.add(grant)
        self.db.flush()
        return grant
