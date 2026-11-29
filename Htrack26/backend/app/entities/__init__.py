"""ORM entities (database tables). Importing this package registers them all."""

from app.entities.consultation import Consultation
from app.entities.diagnostic_result import DiagnosticResult
from app.entities.medical_report import MedicalReport
from app.entities.patient import Patient
from app.entities.patient_session import PatientSession
from app.entities.prescription import Prescription

__all__ = [
    "Consultation",
    "DiagnosticResult",
    "MedicalReport",
    "Patient",
    "PatientSession",
    "Prescription",
]
