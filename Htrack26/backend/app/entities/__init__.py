"""ORM entities (database tables). Importing this package registers them all."""

from app.entities.access import AccessGrant, AccessLogEntry, DoctorNote
from app.entities.admin import Admin, AdminSession
from app.entities.consultation import Consultation
from app.entities.diagnostic_result import DiagnosticResult
from app.entities.doctor import Doctor, DoctorSession
from app.entities.medical_report import MedicalReport
from app.entities.notification import Notification
from app.entities.patient import Patient
from app.entities.patient_session import PatientSession
from app.entities.prescription import Prescription
from app.entities.prescription_access import PrescriptionAccessSchedule
from app.entities.terms import TermsAcceptance

__all__ = [
    "Notification",
    "AccessGrant",
    "AccessLogEntry",
    "Admin",
    "AdminSession",
    "Consultation",
    "DiagnosticResult",
    "Doctor",
    "DoctorNote",
    "DoctorSession",
    "MedicalReport",
    "Patient",
    "PatientSession",
    "Prescription",
    "PrescriptionAccessSchedule",
    "TermsAcceptance",
]
