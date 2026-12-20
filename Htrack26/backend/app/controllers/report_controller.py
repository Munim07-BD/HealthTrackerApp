from fastapi import APIRouter, File, UploadFile
from urllib.parse import quote

from fastapi.responses import Response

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


@router.delete("/{report_id}")
def delete_report(
    patient_id: OwnedPatientId,
    report_id: int,
    reports: ReportService = service(ReportService),
):
    removed = reports.delete(patient_id, report_id)
    return success(
        "Report deleted." + (f" {removed} value(s) read from it were deleted too." if removed else ""),
        report_id=report_id,
        deleted_results=removed,
    )


@router.get("/{report_id}/view")
def view_report(
    patient_id: OwnedPatientId,
    report_id: int,
    reports: ReportService = service(ReportService),
):
    report = reports.get_owned(patient_id, report_id)
    # Files are encrypted at rest, so they are decrypted here rather than streamed from disk.
    name = report.original_filename
    disposition = f"inline; filename*=utf-8''{quote(name)}"
    if name.isascii() and '"' not in name:
        disposition = f"inline; filename=\"{name}\"; filename*=utf-8''{quote(name)}"
    return Response(
        content=reports.read_content(report),
        media_type=report.file_type,
        headers={"Content-Disposition": disposition, "Cache-Control": "no-store"},
    )
