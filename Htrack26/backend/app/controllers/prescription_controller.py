from fastapi import APIRouter, status

from app.controllers.deps import OwnedPatientId, PageQuery, service
from app.models.prescription import PrescriptionCreate
from app.services.prescription_service import PrescriptionService
from app.views.records import PrescriptionView
from app.views.response import paginated, render, success

router = APIRouter(tags=["Prescriptions"])


@router.post("/prescriptions", status_code=status.HTTP_201_CREATED)
def create_prescription(
    data: PrescriptionCreate,
    prescriptions: PrescriptionService = service(PrescriptionService),
):
    return success(
        "Prescription registered successfully.",
        prescription=render(PrescriptionView, prescriptions.create(data)),
    )


@router.get("/patients/{patient_id}/prescriptions")
def list_patient_prescriptions(
    patient_id: OwnedPatientId,
    page: PageQuery,
    prescriptions: PrescriptionService = service(PrescriptionService),
):
    return paginated(
        "prescriptions",
        prescriptions.page_for_patient(patient_id, page.limit, page.offset),
        PrescriptionView,
        patient_id=patient_id,
    )
