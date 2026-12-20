"""Response shapes for doctor accounts, sharing and the doctor portal."""

from dataclasses import asdict
from datetime import date, datetime

from app.entities import Doctor
from app.models.doctor import CurrentDoctor
from app.services.access_service import DoctorAccess, GrantInfo
from app.services.doctor_auth_service import DoctorLoginResult
from app.services.doctor_portal_service import (
    PatientCard,
    PatientOverview,
    PatientPrescriptions,
    PatientReports,
    TestDetail,
    TestSummary,
)
from app.services.prescription_access_service import PRESCRIPTIONS, REPORTS, ResolvedSchedule
from app.services.sharing_service import SharingOverview
from app.views.records import PrescriptionView, ReportView
from app.views.response import ViewModel, render, render_many, success


class DoctorView(ViewModel):
    """A doctor's own account."""

    id: int
    full_name: str
    email: str
    phone: str | None
    specialty: str
    licence_number: str
    verification_status: str
    verification_note: str | None = None
    created_at: datetime


class DoctorPublicView(ViewModel):
    """What patients and other doctors see about a verified doctor."""

    id: int
    full_name: str
    specialty: str


class SharedPatientView(ViewModel):
    """What a doctor sees about a patient who shared data with them."""

    id: int
    patient_code: str | None
    full_name: str
    date_of_birth: date | None


class NoteView(ViewModel):
    id: int
    test_name: str
    note: str
    created_at: datetime


class LogEntryView(ViewModel):
    id: int
    actor: str
    message: str
    created_at: datetime


def _public(doctor: Doctor | None) -> dict | None:
    return render(DoctorPublicView, doctor) if doctor else None


# --- accounts -----------------------------------------------------------------

def doctor_response(message: str, doctor: Doctor) -> dict:
    return success(message, doctor=render(DoctorView, doctor))


def doctor_login_view(result: DoctorLoginResult) -> dict:
    return success(
        "Login successful.",
        access_token=result.access_token,
        token_type="bearer",
        expires_at=result.expires_at.isoformat() if result.expires_at else None,
        role="doctor",
        doctor=render(DoctorView, result.doctor),
    )


def current_doctor_view(doctor: CurrentDoctor) -> dict:
    data = doctor.model_dump(mode="json")
    data["id"] = data.pop("doctor_id")
    return success(doctor=data)


def doctors_view(doctors: list[Doctor]) -> dict:
    return success(doctors=render_many(DoctorPublicView, doctors))


# --- grants -------------------------------------------------------------------

def grant_view(info: GrantInfo) -> dict:
    effective, grant = info.effective, info.effective.grant
    return {
        "id": grant.id,
        "kind": grant.kind,
        "status": effective.status,
        "test_names": effective.test_names,
        "expires_at": effective.expires_at.isoformat(),
        "reason": grant.reason,
        "created_at": grant.created_at.isoformat() if grant.created_at else None,
        "doctor": _public(info.doctor),
        "added_by": _public(info.added_by),
        "patient": render(SharedPatientView, info.patient) if info.patient else None,
    }


def grant_response(message: str, info: GrantInfo) -> dict:
    return success(message, grant=grant_view(info))


def sharing_view(overview: SharingOverview) -> dict:
    grants = [grant_view(info) for info in overview.grants]
    return success(
        available_tests=overview.available_tests,
        needs_approval=[g for g in grants if g["status"] == "pending"],
        active=[g for g in grants if g["status"] == "active"],
        ended=[g for g in grants if g["status"] not in ("pending", "active")][:30],
    )


# --- doctor portal ------------------------------------------------------------

def _access(access: DoctorAccess) -> dict:
    return {"test_names": access.test_names, "expires_at": access.expires_at.isoformat()}


def _latest(summary: TestSummary) -> dict | None:
    latest = summary.latest
    if latest is None:
        return None
    return {"value": latest.value, "unit": latest.unit, "test_date": latest.test_date.isoformat()}


def patient_cards_view(cards: list[PatientCard]) -> dict:
    return success(
        patients=[
            {"patient": render(SharedPatientView, card.patient), "access": _access(card.access), "flag": card.flag}
            for card in cards
        ]
    )


def patient_overview_view(overview: PatientOverview) -> dict:
    return success(
        patient=render(SharedPatientView, overview.patient),
        access=_access(overview.access),
        tests=[
            {
                "test_name": t.test_name,
                "count": len(t.results),
                "latest": _latest(t),
                "trend": t.trend.label,
            }
            for t in overview.tests
        ],
        care_team=render_many(DoctorPublicView, overview.care_team),
        prescription_access=prescription_access_view(overview.prescription_access),
        report_access=prescription_access_view(overview.prescription_access, REPORTS),
    )


def test_detail_view(detail: TestDetail) -> dict:
    summary = detail.summary
    return success(
        patient=render(SharedPatientView, detail.patient),
        access=_access(detail.access),
        test_name=summary.test_name,
        latest=_latest(summary),
        trend=summary.trend.label,
        rules=[asdict(rule) for rule in summary.trend.rules],
        results=[
            {
                "id": r.id,
                "value": r.value,
                "unit": r.unit,
                "test_date": r.test_date.isoformat(),
                "reference_low": r.reference_low,
                "reference_high": r.reference_high,
            }
            for r in summary.results
        ],
        notes=render_many(NoteView, detail.notes),
    )


def referrals_view(infos: list[GrantInfo]) -> dict:
    return success(referrals=[grant_view(info) for info in infos])


def prescription_access_view(schedule: ResolvedSchedule, kind: str = PRESCRIPTIONS) -> dict:
    """The doctor's own access hours, as an admin set them. ``open_now`` and
    ``message`` are about ``kind``: prescriptions, or medical reports."""
    return {
        "source": schedule.source,
        "enabled": schedule.allows(kind),
        "prescriptions": schedule.prescriptions,
        "reports": schedule.reports,
        "timezone": schedule.timezone,
        "windows": schedule.windows,
        "summary": schedule.summary,
        "open_now": schedule.open_for(kind),
        "opens_at": schedule.opens_at.isoformat() if schedule.opens_at and schedule.allows(kind) else None,
        "closes_at": schedule.closes_at.isoformat() if schedule.closes_at and schedule.allows(kind) else None,
        "message": None if schedule.open_for(kind) else schedule.closed_message_for(kind),
    }


def my_access_view(schedule: ResolvedSchedule) -> dict:
    """Both kinds, for the doctor's own account page."""
    return {
        **prescription_access_view(schedule, PRESCRIPTIONS),
        "report_access": prescription_access_view(schedule, REPORTS),
    }


def reports_view(result: PatientReports) -> dict:
    page = result.page
    return success(
        patient=render(SharedPatientView, result.patient),
        report_access=prescription_access_view(result.access, REPORTS),
        total_reports=page.total,
        limit=page.limit,
        offset=page.offset,
        reports=render_many(ReportView, page.items),
    )


def prescriptions_view(result: PatientPrescriptions) -> dict:
    page = result.page
    return success(
        patient=render(SharedPatientView, result.patient),
        prescription_access=prescription_access_view(result.prescription_access),
        total_prescriptions=page.total,
        limit=page.limit,
        offset=page.offset,
        prescriptions=render_many(PrescriptionView, page.items),
    )
