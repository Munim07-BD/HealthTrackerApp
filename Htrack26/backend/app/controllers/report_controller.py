from fastapi import APIRouter, File, UploadFile
from fastapi.responses import FileResponse

from app.controllers.deps import OwnedPatientId, PageQuery, service
from app.core.config import settings
from app.services.report_service import ReportService
from app.views.records import ReportView
from app.views.response import paginated, render, success

router = APIRouter(prefix="/patients/{patient_id}/reports", tags=["Medical Reports"])


@router.post("")
def upload_report(
    patient_id: OwnedPatientId,
    file: UploadFile = File(...),
    reports: ReportService = service(ReportService),
):
    # Read one byte past the limit so oversize files are detected without loading more.
    content = file.file.read(settings.max_upload_bytes + 1)
    report = reports.upload(patient_id, file.filename, file.content_type, content)
    return success(
        "Medical report uploaded successfully.",
        report=render(ReportView, report, exclude={"created_at"}),
    )


@router.get("")
def list_reports(
    patient_id: OwnedPatientId,
    page: PageQuery,
    reports: ReportService = service(ReportService),
):
    return paginated(
        "reports",
        reports.page_for_patient(patient_id, page.limit, page.offset),
        ReportView,
        patient_id=patient_id,
    )


@router.get("/{report_id}/view")
def view_report(
    patient_id: OwnedPatientId,
    report_id: int,
    reports: ReportService = service(ReportService),
):
    report = reports.get_owned(patient_id, report_id)
    return FileResponse(
        path=reports.file_path(report),
        media_type=report.file_type,
        filename=report.original_filename,
        content_disposition_type="inline",
    )
