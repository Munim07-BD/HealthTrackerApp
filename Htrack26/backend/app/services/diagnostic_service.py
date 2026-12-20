from collections import defaultdict
from dataclasses import asdict

from pdfplumber.utils.exceptions import PdfminerException
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ServiceUnavailableError, UnprocessableError
from app.entities import DiagnosticResult
from app.models.diagnostic import DiagnosticResultBatch, DiagnosticResultCreate
from app.repositories.doctor_repository import DoctorRepository
from app.repositories.record_repositories import DiagnosticResultRepository
from app.services.report_extraction import extract_candidates, reading_notice, specialty_for
from app.services.notification_service import NOT_A_DIAGNOSIS, NotificationService, trend_alert_text
from app.services.report_service import ReportService
from app.services.lab_names import canonical_name
from app.services.trend_analysis import analyze_results


class DiagnosticService:
    def __init__(self, db: Session):
        self.db = db
        self.results = DiagnosticResultRepository(db)
        self.reports = ReportService(db)
        self.doctors = DoctorRepository(db)
        self.notifications = NotificationService(db)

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
            title, message = trend_alert_text(latest.test_name, trend, specialty)
            alerts.append({
                "result_id": latest.id,
                "test_name": latest.test_name,
                "unit": latest.unit,
                "label": trend.label,
                "title": title,
                "message": message,
                "advice": NOT_A_DIAGNOSIS,
                "rules": [asdict(rule) for rule in trend.rules if rule.fired],
                "specialty": specialty,
                "doctors": suggestions[specialty],
            })
        return alerts

    def create(self, patient_id: int, data: DiagnosticResultCreate) -> DiagnosticResult:
        if data.report_id is not None:
            self.reports.get_owned(patient_id, data.report_id)
        result = self.results.save(self._entity(patient_id, data))
        self._alert_if_concerning(patient_id, result)
        return result

    def create_many(self, patient_id: int, data: DiagnosticResultBatch) -> list[DiagnosticResult]:
        """Save every reviewed value of one report together: all of them or none."""
        if data.report_id is not None:
            self.reports.get_owned(patient_id, data.report_id)
        entities = [
            self._entity(patient_id, item.model_copy(update={"report_id": data.report_id}))
            for item in data.results
        ]
        self.db.add_all(entities)
        self.db.commit()
        for entity in entities:
            self.db.refresh(entity)
        # One alert check per test series, using its newest saved value.
        latest: dict[tuple[str, str], DiagnosticResult] = {}
        for entity in entities:
            key = (entity.test_name.casefold(), entity.unit.casefold())
            if key not in latest or (entity.test_date, entity.id) >= (latest[key].test_date, latest[key].id):
                latest[key] = entity
        for entity in latest.values():
            self._alert_if_concerning(patient_id, entity)
        return entities

    @staticmethod
    def _entity(patient_id: int, data: DiagnosticResultCreate) -> DiagnosticResult:
        """A result under its standard name, keeping the name as it was written."""
        values = data.model_dump()
        written = values.pop("reported_name") or data.test_name
        values["test_name"] = canonical_name(data.test_name)
        return DiagnosticResult(patient_id=patient_id, reported_name=written, **values)

    def _alert_if_concerning(self, patient_id: int, result: DiagnosticResult) -> None:
        """Send a "possible trend" notification when the new result makes its series concerning."""
        key = (result.test_name.casefold(), result.unit.casefold())
        series = [
            r for r in self.results.all_by_patient(patient_id)
            if (r.test_name.casefold(), r.unit.casefold()) == key
        ]
        if not series or series[-1].id != result.id:
            return  # an older result was back-filled: the latest reading has not changed
        trend = analyze_results(series)
        if trend.is_concerning:
            self.notifications.trend_alert(patient_id, result.test_name, trend, specialty_for(result.test_name))
            self.db.commit()

    def delete_series(self, patient_id: int, test_name: str, unit: str) -> int:
        removed = self.results.delete_series(patient_id, test_name, unit)
        if not removed:
            raise NotFoundError(f"No saved {test_name} ({unit}) results to delete.")
        return removed

    def extract_from_report(self, patient_id: int, report_id: int) -> dict:
        """The values read from a report, and a hint when the reading may be incomplete."""
        report = self.reports.get_owned(patient_id, report_id)
        content = self.reports.read_content(report)
        try:
            candidates = extract_candidates(content, is_pdf=report.is_pdf)
        except (ServiceUnavailableError, UnprocessableError):
            raise
        except (OSError, ValueError, PdfminerException) as exc:
            raise UnprocessableError("Unable to read this report.") from exc
        return {"candidates": candidates, "notice": reading_notice(content, is_pdf=report.is_pdf, candidates=candidates)}
