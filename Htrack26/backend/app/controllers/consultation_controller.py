from fastapi import APIRouter, status

from app.controllers.deps import OwnedPatientId, PageQuery, service
from app.models.consultation import ConsultationCreate, ConsultationStatusUpdate
from app.services.consultation_service import ConsultationService
from app.views.records import ConsultationView
from app.views.response import paginated, render, success

router = APIRouter(tags=["Consultations"])


@router.post("/consultations", status_code=status.HTTP_201_CREATED)
def create_consultation(
    data: ConsultationCreate,
    consultations: ConsultationService = service(ConsultationService),
):
    return success(
        "Consultation registered successfully.",
        consultation=render(ConsultationView, consultations.create(data)),
    )


@router.get("/patients/{patient_id}/consultations")
def list_patient_consultations(
    patient_id: OwnedPatientId,
    page: PageQuery,
    consultations: ConsultationService = service(ConsultationService),
):
    return paginated(
        "consultations",
        consultations.page_for_patient(patient_id, page.limit, page.offset),
        ConsultationView,
        patient_id=patient_id,
    )


@router.put("/consultations/{consultation_id}")
def update_consultation_status(
    consultation_id: int,
    data: ConsultationStatusUpdate,
    consultations: ConsultationService = service(ConsultationService),
):
    return success(
        "Consultation status updated successfully.",
        consultation=render(ConsultationView, consultations.update_status(consultation_id, data.status)),
    )
