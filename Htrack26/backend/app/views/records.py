"""Response shapes for patient-owned records."""

from datetime import date, datetime

from app.views.response import ViewModel


class ConsultationView(ViewModel):
    id: int
    patient_id: int
    doctor_name: str
    consultation_date: date
    reason: str
    status: str
    created_at: datetime


class PrescriptionView(ViewModel):
    id: int
    patient_id: int
    consultation_id: int | None
    doctor_name: str
    prescription_details: str
    prescribed_date: date
    created_at: datetime


class ReportView(ViewModel):
    id: int
    patient_id: int
    original_filename: str
    file_type: str
    file_size: int
    upload_status: str
    created_at: datetime


class DiagnosticResultView(ViewModel):
    id: int
    patient_id: int
    report_id: int | None
    test_name: str
    reported_name: str | None = None
    value: float
    unit: str
    test_date: date
    reference_low: float | None
    reference_high: float | None
