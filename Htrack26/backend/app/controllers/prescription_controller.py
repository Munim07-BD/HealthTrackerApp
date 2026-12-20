from fastapi import APIRouter, File, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from app.controllers.deps import CurrentUser, OwnedPatientId, PageQuery, VerifiedDoctor, service
from app.core.config import settings
from app.core.rate_limit import limit, report_reading
from app.models.prescription import PrescriptionCreate
from app.services.prescription_reader import read_prescription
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


async def _read(file: UploadFile, who: str) -> dict:
    # Reading a photo is CPU-heavy, so each account gets a fair share.
    limit(report_reading, who, "You are reading prescriptions too quickly. Please wait a minute.")
    # One byte past the limit so oversize files are detected without reading more.
    content = await file.read(settings.max_upload_bytes + 1)
    result = await run_in_threadpool(read_prescription, content, file.content_type)
    return success("Prescription read. Please check every medicine before relying on it.", **result)


@router.post("/auth/prescriptions/read-handwriting")
async def patient_read_handwriting(current: CurrentUser, file: UploadFile = File(...)):
    """Read medicine names from a photo of a handwritten prescription (not stored)."""
    return await _read(file, f"patient-{current.patient_id}")


@router.post("/doctor/prescriptions/read-handwriting")
async def doctor_read_handwriting(current: VerifiedDoctor, file: UploadFile = File(...)):
    return await _read(file, f"doctor-{current.doctor_id}")
