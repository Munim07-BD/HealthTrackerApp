"""Repositories for patient-owned records.

Everything they need (paging, lookups scoped to a patient) comes from
BaseRepository; each one only declares its entity and default ordering.
"""

from sqlalchemy import delete, select

from app.entities import Consultation, DiagnosticResult, MedicalReport, Prescription
from app.repositories.base import BaseRepository


class ConsultationRepository(BaseRepository[Consultation]):
    entity = Consultation
    default_order = (Consultation.consultation_date.desc(), Consultation.id.desc())


class PrescriptionRepository(BaseRepository[Prescription]):
    entity = Prescription
    default_order = (Prescription.prescribed_date.desc(), Prescription.id.desc())


class MedicalReportRepository(BaseRepository[MedicalReport]):
    entity = MedicalReport
    default_order = (MedicalReport.id.desc(),)


class DiagnosticResultRepository(BaseRepository[DiagnosticResult]):
    entity = DiagnosticResult
    default_order = (DiagnosticResult.test_date, DiagnosticResult.id)

    def test_names(self, patient_id: int) -> list[str]:
        return list(
            self.db.scalars(
                select(DiagnosticResult.test_name)
                .where(DiagnosticResult.patient_id == patient_id)
                .distinct()
                .order_by(DiagnosticResult.test_name)
            )
        )

    def delete_series(self, patient_id: int, test_name: str, unit: str) -> int:
        """Delete one patient's results for a test and unit. Returns how many were removed."""
        removed = self.db.execute(
            delete(DiagnosticResult).where(
                DiagnosticResult.patient_id == patient_id,
                DiagnosticResult.test_name == test_name,
                DiagnosticResult.unit == unit,
            )
        ).rowcount
        self.db.commit()
        return removed

    def for_test(self, patient_id: int, test_name: str) -> list[DiagnosticResult]:
        """One test's results, oldest first."""
        return list(
            self.db.scalars(
                self._by_patient(patient_id).where(DiagnosticResult.test_name == test_name)
            )
        )
