"""Diagnostic results (health trends) and PDF value extraction for the logged-in patient."""

from fastapi import APIRouter

from app.controllers.deps import CurrentUser, service
from app.models.diagnostic import DiagnosticResultCreate
from app.services.diagnostic_service import DiagnosticService
from app.views.records import DiagnosticResultView
from app.views.response import render_many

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


@router.get("/reports/{report_id}/extract")
def extract_report_values(
    report_id: int,
    current: CurrentUser,
    diagnostics: DiagnosticService = service(DiagnosticService),
):
    return {"candidates": diagnostics.extract_from_report(current.patient_id, report_id)}
