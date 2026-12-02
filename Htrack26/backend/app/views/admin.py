"""Response shapes for the admin portal."""

from datetime import date, datetime

from app.entities import Admin, Doctor
from app.models.admin import CurrentAdmin
from app.repositories.admin_repository import DOCTOR_SUSPENDED
from app.services.admin_auth_service import AdminLoginResult
from app.services.admin_service import (
    AccessOverview,
    Dashboard,
    DoctorDetail,
    DoctorPage,
    DoctorRow,
    PatientDetail,
    PatientPage,
)
from app.services.prescription_access_service import ResolvedSchedule
from app.views.response import ViewModel, render, render_many, success


class AdminView(ViewModel):
    id: int
    full_name: str
    email: str
    is_active: bool
    registration_status: str | None
    last_login_at: datetime | None
    created_at: datetime


class AdminDoctorView(ViewModel):
    """Everything an admin needs to review a doctor."""

    id: int
    full_name: str
    email: str
    phone: str | None
    specialty: str
    licence_number: str
    verification_status: str
    verification_note: str | None
    verified_at: datetime | None
    is_active: bool
    created_at: datetime


class AdminPatientView(ViewModel):
    """Account details only: admins never see medical content."""

    id: int
    patient_code: str | None
    full_name: str
    email: str | None
    phone: str | None
    date_of_birth: date | None
    is_active: bool
    created_at: datetime


class AuditEntryView(ViewModel):
    id: int
    admin_name: str
    action: str
    target_type: str | None
    target_id: int | None
    message: str
    created_at: datetime


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def schedule_view(schedule: ResolvedSchedule) -> dict:
    return {
        "source": schedule.source,
        "enabled": schedule.enabled,
        "timezone": schedule.timezone,
        "windows": schedule.windows,
        "summary": schedule.summary,
        "open_now": schedule.open_now,
        "opens_at": _iso(schedule.opens_at),
        "closes_at": _iso(schedule.closes_at),
        "updated_at": _iso(schedule.updated_at),
    }


def doctor_view(doctor: Doctor) -> dict:
    data = render(AdminDoctorView, doctor)
    data["account_status"] = doctor.verification_status if doctor.is_active else DOCTOR_SUSPENDED
    return data


def _doctor_row(row: DoctorRow) -> dict:
    return doctor_view(row.doctor) | {"prescription_access": schedule_view(row.schedule)}


# --- auth -----------------------------------------------------------------------

def admin_login_view(result: AdminLoginResult) -> dict:
    return success(
        "Login successful.",
        access_token=result.access_token,
        token_type="bearer",
        expires_at=result.expires_at.isoformat(),
        role="admin",
        admin=render(AdminView, result.admin),
    )


def current_admin_view(admin: CurrentAdmin) -> dict:
    data = admin.model_dump(mode="json")
    data["id"] = data.pop("admin_id")
    return success(admin=data)


# --- doctors ----------------------------------------------------------------------

def doctor_page_view(result: DoctorPage) -> dict:
    page = result.page
    return success(
        counts=result.counts,
        total_doctors=page.total,
        limit=page.limit,
        offset=page.offset,
        doctors=[_doctor_row(row) for row in page.items],
    )


def doctor_detail_view(detail: DoctorDetail) -> dict:
    return success(
        doctor=doctor_view(detail.doctor),
        prescription_access=schedule_view(detail.schedule),
        default_prescription_access=schedule_view(detail.default_schedule),
        stats={
            "active_patients": detail.active_patients,
            "notes_written": detail.notes_written,
            "referrals_sent": detail.referrals_sent,
        },
        activity=render_many(AuditEntryView, detail.activity),
    )


def doctor_response(message: str, doctor: Doctor) -> dict:
    return success(message, doctor=doctor_view(doctor))


def schedule_response(message: str, schedule: ResolvedSchedule) -> dict:
    return success(message, prescription_access=schedule_view(schedule))


def access_overview_view(overview: AccessOverview) -> dict:
    return success(default=schedule_view(overview.default), doctors=[_doctor_row(row) for row in overview.doctors])


# --- patients ---------------------------------------------------------------------

def patient_page_view(result: PatientPage) -> dict:
    page = result.page
    return success(
        counts=result.counts,
        total_patients=page.total,
        limit=page.limit,
        offset=page.offset,
        patients=render_many(AdminPatientView, page.items),
    )


def patient_detail_view(detail: PatientDetail) -> dict:
    return success(
        patient=render(AdminPatientView, detail.patient),
        record_counts=detail.record_counts,
        doctors_with_access=[
            {
                "id": item.doctor.id,
                "full_name": item.doctor.full_name,
                "specialty": item.doctor.specialty,
                "kind": item.kind,
                "expires_at": item.expires_at.isoformat(),
                "test_count": item.test_count,
            }
            for item in detail.doctors_with_access
        ],
        activity=render_many(AuditEntryView, detail.activity),
    )


def patient_response(message: str, patient) -> dict:
    return success(message, patient=render(AdminPatientView, patient))


# --- admins and dashboard -----------------------------------------------------------

def admins_view(admins: list[Admin], current_id: int, can_review: bool) -> dict:
    return success(
        admins=[render(AdminView, a) | {"is_you": a.id == current_id} for a in admins],
        can_review=can_review,
    )


def admin_response(message: str, admin: Admin) -> dict:
    return success(message, admin=render(AdminView, admin))


def dashboard_view(data: Dashboard) -> dict:
    return success(
        doctors=data.doctor_counts,
        patients=data.patient_counts,
        records=data.record_counts,
        active_grants=data.active_grants,
        prescription_access={
            "default": schedule_view(data.default_schedule),
            "custom_schedules": data.custom_schedules,
            "doctors_open_now": data.doctors_open_now,
            "approved_doctors": data.approved_doctors,
        },
        pending_doctors=[doctor_view(d) for d in data.pending_doctors],
        pending_admins=data.pending_admins,
        recent_activity=render_many(AuditEntryView, data.recent_activity),
    )
