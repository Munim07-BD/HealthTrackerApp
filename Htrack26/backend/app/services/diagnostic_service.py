from collections import defaultdict
from dataclasses import asdict

from pdfplumber.utils.exceptions import PdfminerException
from sqlalchemy.orm import Session

from app.core.exceptions import ServiceUnavailableError, UnprocessableError
from app.entities import DiagnosticResult
from app.models.diagnostic import DiagnosticResultCreate
from app.repositories.doctor_repository import DoctorRepository
from app.repositories.record_repositories import DiagnosticResultRepository
from app.services.report_extraction import extract_candidates, specialty_for
from app.services.report_service import ReportService
from app.services.trend_analysis import analyze_results


class DiagnosticService:
    def __init__(self, db: Session):
        self.results = DiagnosticResultRepository(db)
        self.reports = ReportService(db)
        self.doctors = DoctorRepository(db)

    def list_for_patient(self, patient_id: int) -> list[DiagnosticResult]:
        return self.results.all_by_patient(patient_id)

    def alerts(self, results: list[DiagnosticResult]) -> list[dict]:
        groups = defaultdict(list)
        for result in results:
            groups[result.test_name.casefold(), result.unit.casefold()].append(result)

        alerts = []
        suggestions = {}
        for series in groups.values():
            trend = analyze_results(series)
            if not trend.is_concerning:
                continue
            latest = series[-1]
            specialty = specialty_for(latest.test_name)
            if specialty not in suggestions:
                suggestions[specialty] = [
                    {"id": doctor.id, "full_name": doctor.full_name}
                    for doctor in self.doctors.search_verified(None, specialty, limit=3)
                ]
            alerts.append({
                "result_id": latest.id,
                "test_name": latest.test_name,
                "unit": latest.unit,
                "label": trend.label,
                "rules": [asdict(rule) for rule in trend.rules if rule.fired],
                "specialty": specialty,
                "doctors": suggestions[specialty],
            })
        return alerts

    def create(self, patient_id: int, data: DiagnosticResultCreate) -> DiagnosticResult:
        if data.report_id is not None:
            self.reports.get_owned(patient_id, data.report_id)
        return self.results.save(DiagnosticResult(patient_id=patient_id, **data.model_dump()))

    def extract_from_report(self, patient_id: int, report_id: int) -> list[dict]:
        report = self.reports.get_owned(patient_id, report_id)
        path = self.reports.file_path(report)
        try:
            return extract_candidates(path, is_pdf=report.is_pdf)
        except (ServiceUnavailableError, UnprocessableError):
            raise
        except (OSError, ValueError, PdfminerException) as exc:
            raise UnprocessableError("Unable to read this report.") from exc
