from sqlalchemy.orm import Session

from app.core.exceptions import BadRequestError, ServiceUnavailableError, UnprocessableError
from app.entities import DiagnosticResult
from app.models.diagnostic import DiagnosticResultCreate
from app.repositories.record_repositories import DiagnosticResultRepository
from app.services.report_extraction import extract_candidates
from app.services.report_service import ReportService


class DiagnosticService:
    def __init__(self, db: Session):
        self.results = DiagnosticResultRepository(db)
        self.reports = ReportService(db)

    def list_for_patient(self, patient_id: int) -> list[DiagnosticResult]:
        return self.results.all_by_patient(patient_id)

    def create(self, patient_id: int, data: DiagnosticResultCreate) -> DiagnosticResult:
        if data.report_id is not None:
            self.reports.get_owned(patient_id, data.report_id)
        return self.results.save(DiagnosticResult(patient_id=patient_id, **data.model_dump()))

    def extract_from_report(self, patient_id: int, report_id: int) -> list[dict]:
        report = self.reports.get_owned(patient_id, report_id)
        if not report.is_pdf:
            raise BadRequestError("Only text-based PDF extraction is supported.")
        path = self.reports.file_path(report)
        try:
            return extract_candidates(path)
        except ImportError:
            raise ServiceUnavailableError("Install pdfplumber in the backend environment.")
        except Exception:
            raise UnprocessableError("Unable to extract PDF text.")
