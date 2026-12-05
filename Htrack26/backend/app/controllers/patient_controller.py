from fastapi import APIRouter, Query, status

from app.controllers.deps import AdminUser, OwnedPatientId, PageQuery, service
from app.models.patient import PatientCreate
from app.services.patient_service import PatientService
from app.views.patient import PatientView, patient_response
from app.views.response import paginated, render, success

router = APIRouter(prefix="/patients", tags=["Patients"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_patient(data: PatientCreate, patients: PatientService = service(PatientService)):
    return patient_response("Patient registered successfully.", patients.create(data))


# The patient directory (list, search, edit, deactivate) is for admins only.

@router.get("")
def list_patients(_: AdminUser, page: PageQuery, patients: PatientService = service(PatientService)):
    return paginated("patients", patients.page_active(page.limit, page.offset), PatientView)


# Declared before "/{patient_id}" so "search" is not parsed as an id.
@router.get("/search")
def search_patients(
    _: AdminUser,
    page: PageQuery,
    q: str = Query(min_length=1, max_length=120),
    patients: PatientService = service(PatientService),
):
    term = q.strip()
    return paginated(
        "patients",
        patients.search(term, page.limit, page.offset),
        PatientView,
        total_key="total_results",
        search_query=term,
    )


@router.get("/{patient_id}")
def get_patient(patient_id: OwnedPatientId, patients: PatientService = service(PatientService)):
    return success(patient=render(PatientView, patients.require_active(patient_id)))


@router.put("/{patient_id}")
def update_patient(
    _: AdminUser,
    patient_id: int,
    data: PatientCreate,
    patients: PatientService = service(PatientService),
):
    return patient_response("Patient updated successfully.", patients.update(patient_id, data))


@router.delete("/{patient_id}")
def deactivate_patient(_: AdminUser, patient_id: int, patients: PatientService = service(PatientService)):
    patients.deactivate(patient_id)
    return success("Patient deactivated successfully.", patient_id=patient_id)
