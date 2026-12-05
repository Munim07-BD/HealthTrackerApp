"""Admin portal: dashboard, doctor verification, prescription access hours,
patient accounts, admin accounts and the activity log. Every route needs an admin.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status

from app.controllers.deps import AdminUser, DbSession, PageQuery
from app.models.admin import (
    AdminCreate,
    DoctorStatusFilter,
    PatientStatusFilter,
    RequiredNote,
    ReviewNote,
    ScheduleUpdate,
)
from app.services.access_hours import timezone_names
from app.services.admin_service import (
    AdminAccountService,
    AdminDoctorService,
    AdminOverviewService,
    AdminPatientService,
)
from app.services.prescription_access_service import default_timezone
from app.views.admin import (
    AuditEntryView,
    access_overview_view,
    admin_response,
    admins_view,
    dashboard_view,
    doctor_detail_view,
    doctor_page_view,
    doctor_response,
    patient_detail_view,
    patient_page_view,
    patient_response,
    schedule_response,
)
from app.views.response import paginated, success

router = APIRouter(prefix="/admin", tags=["Admin portal"])

SearchTerm = Annotated[str | None, Query(max_length=120)]


def _doctors(db: DbSession, admin: AdminUser) -> AdminDoctorService:
    return AdminDoctorService(db, admin)


def _patients(db: DbSession, admin: AdminUser) -> AdminPatientService:
    return AdminPatientService(db, admin)


def _accounts(db: DbSession, admin: AdminUser) -> AdminAccountService:
    return AdminAccountService(db, admin)


def _overview(db: DbSession, admin: AdminUser) -> AdminOverviewService:
    return AdminOverviewService(db, admin)


Doctors = Annotated[AdminDoctorService, Depends(_doctors)]
Patients = Annotated[AdminPatientService, Depends(_patients)]
Accounts = Annotated[AdminAccountService, Depends(_accounts)]
Overview = Annotated[AdminOverviewService, Depends(_overview)]


# --- dashboard and activity -----------------------------------------------------

@router.get("/dashboard")
def dashboard(overview: Overview):
    return dashboard_view(overview.dashboard())


@router.get("/activity")
def activity(
    overview: Overview,
    page: PageQuery,
    target: Literal["doctor", "patient", "admin", "settings"] | None = None,
):
    return paginated("entries", overview.activity(page.limit, page.offset, target), AuditEntryView)


@router.get("/timezones")
def timezones(_: AdminUser):
    return success(default=default_timezone(), timezones=timezone_names())


# --- doctors ----------------------------------------------------------------------

@router.get("/doctors")
def list_doctors(doctors: Doctors, page: PageQuery, status: DoctorStatusFilter = "all", q: SearchTerm = None):
    return doctor_page_view(doctors.search(status, q, page.limit, page.offset))


@router.get("/doctors/{doctor_id}")
def doctor_detail(doctor_id: int, doctors: Doctors):
    return doctor_detail_view(doctors.detail(doctor_id))


@router.post("/doctors/{doctor_id}/approve")
def approve_doctor(doctor_id: int, doctors: Doctors, data: ReviewNote | None = None):
    doctor = doctors.approve(doctor_id, data.note if data else None)
    return doctor_response("Doctor approved. They can now see patients who share data with them.", doctor)


@router.post("/doctors/{doctor_id}/reject")
def reject_doctor(doctor_id: int, data: RequiredNote, doctors: Doctors):
    return doctor_response("Doctor rejected. They will see your reason when they log in.",
                           doctors.reject(doctor_id, data.note))


@router.post("/doctors/{doctor_id}/reopen")
def reopen_review(doctor_id: int, doctors: Doctors):
    return doctor_response("Doctor moved back to pending review.", doctors.reset_to_pending(doctor_id))


@router.post("/doctors/{doctor_id}/suspend")
def suspend_doctor(doctor_id: int, doctors: Doctors, data: ReviewNote | None = None):
    return doctor_response("Doctor suspended and logged out.", doctors.suspend(doctor_id, data.note if data else None))


@router.post("/doctors/{doctor_id}/reactivate")
def reactivate_doctor(doctor_id: int, doctors: Doctors, data: ReviewNote | None = None):
    return doctor_response("Doctor reactivated.", doctors.reactivate(doctor_id, data.note if data else None))


@router.put("/doctors/{doctor_id}/prescription-access")
def set_doctor_hours(doctor_id: int, data: ScheduleUpdate, doctors: Doctors):
    return schedule_response("Prescription access hours saved.", doctors.set_hours(doctor_id, data))


@router.delete("/doctors/{doctor_id}/prescription-access")
def use_default_hours(doctor_id: int, doctors: Doctors):
    return schedule_response("This doctor now follows the default hours.", doctors.use_default_hours(doctor_id))


# --- prescription access defaults -------------------------------------------------

@router.get("/prescription-access")
def access_overview(doctors: Doctors):
    return access_overview_view(doctors.access_overview())


@router.put("/prescription-access/default")
def set_default_hours(data: ScheduleUpdate, doctors: Doctors):
    return schedule_response("Default hours saved.", doctors.set_default_hours(data))


@router.delete("/prescription-access/default")
def clear_default_hours(doctors: Doctors):
    return schedule_response("Default hours removed.", doctors.clear_default_hours())


# --- patients ---------------------------------------------------------------------

@router.get("/patients")
def list_patients(patients: Patients, page: PageQuery, status: PatientStatusFilter = "all", q: SearchTerm = None):
    return patient_page_view(patients.search(status, q, page.limit, page.offset))


@router.get("/patients/{patient_id}")
def patient_detail(patient_id: int, patients: Patients):
    return patient_detail_view(patients.detail(patient_id))


@router.post("/patients/{patient_id}/deactivate")
def deactivate_patient(patient_id: int, patients: Patients, data: ReviewNote | None = None):
    return patient_response("Patient deactivated and logged out.",
                            patients.deactivate(patient_id, data.note if data else None))


@router.post("/patients/{patient_id}/reactivate")
def reactivate_patient(patient_id: int, patients: Patients, data: ReviewNote | None = None):
    return patient_response("Patient reactivated.", patients.reactivate(patient_id, data.note if data else None))


# --- admin accounts ---------------------------------------------------------------

@router.get("/admins")
def list_admins(accounts: Accounts, current: AdminUser):
    return admins_view(accounts.all(), current.admin_id, accounts.can_review)


@router.post("/admins/{admin_id}/approve")
def approve_admin(admin_id: int, accounts: Accounts):
    return admin_response("Admin registration approved.", accounts.review(admin_id, approved=True))


@router.post("/admins/{admin_id}/reject")
def reject_admin(admin_id: int, accounts: Accounts):
    return admin_response("Admin registration rejected.", accounts.review(admin_id, approved=False))


@router.post("/admins", status_code=status.HTTP_201_CREATED)
def create_admin(data: AdminCreate, accounts: Accounts):
    return admin_response("Admin account created.", accounts.create(data))


@router.post("/admins/{admin_id}/deactivate")
def deactivate_admin(admin_id: int, accounts: Accounts):
    return admin_response("Admin deactivated and logged out.", accounts.deactivate(admin_id))


@router.post("/admins/{admin_id}/reactivate")
def reactivate_admin(admin_id: int, accounts: Accounts):
    return admin_response("Admin reactivated.", accounts.reactivate(admin_id))
