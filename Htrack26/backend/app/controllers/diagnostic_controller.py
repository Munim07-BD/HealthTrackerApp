"""Diagnostic results (health trends) and PDF value extraction for the logged-in patient."""

from fastapi import APIRouter, Query

from app.controllers.deps import CurrentUser, service
from app.core.rate_limit import limit, report_reading
from app.models.diagnostic import DiagnosticResultBatch, DiagnosticResultCreate
from app.services.diagnostic_service import DiagnosticService
from app.views.records import DiagnosticResultView
from app.views.response import render_many, success

router = APIRouter(prefix="/auth", tags=["Diagnostic Results"])


@router.get("/results")
def list_results(current: CurrentUser, diagnostics: DiagnosticService = service(DiagnosticService)):
    results = diagnostics.list_for_patient(current.patient_id)
    return {"results": render_many(DiagnosticResultView, results), "alerts": diagnostics.alerts(results)}


@router.post("/results")
def create_result(
    data: DiagnosticResultCreate,
    current: CurrentUser,
    diagnostics: DiagnosticService = service(DiagnosticService),
):
    return {"id": diagnostics.create(current.patient_id, data).id}


@router.post("/results/batch")
def create_results(
    data: DiagnosticResultBatch,
    current: CurrentUser,
    diagnostics: DiagnosticService = service(DiagnosticService),
):
    """Save every value checked on the review screen in one go (all or nothing)."""
    saved = diagnostics.create_many(current.patient_id, data)
    return success(f"Saved {len(saved)} value(s).", ids=[result.id for result in saved])


@router.delete("/results")
def delete_result_series(
    current: CurrentUser,
    test_name: str = Query(min_length=1, max_length=100),
    unit: str = Query(min_length=1, max_length=40),
    diagnostics: DiagnosticService = service(DiagnosticService),
):
    """Delete every saved result for one test and unit (one Health Trends chart)."""
    removed = diagnostics.delete_series(current.patient_id, test_name, unit)
    return success(f"Deleted {removed} {test_name} result(s).", deleted=removed)


@router.get("/reports/{report_id}/extract")
def extract_report_values(
    report_id: int,
    current: CurrentUser,
    diagnostics: DiagnosticService = service(DiagnosticService),
):
    # Reading a scanned report is slow and CPU-heavy, so each patient gets a fair share.
    limit(report_reading, str(current.patient_id), "You are reading reports too quickly. Please wait a minute.")
    return diagnostics.extract_from_report(current.patient_id, report_id)
