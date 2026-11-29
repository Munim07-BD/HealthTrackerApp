from datetime import date, datetime

from app.entities import Patient
from app.services.patient_service import MedicalHistory
from app.views.response import ViewModel, render, success


class PatientView(ViewModel):
    id: int
    patient_code: str | None
    full_name: str
    email: str | None
    phone: str | None
    date_of_birth: date | None
    created_at: datetime


def patient_response(message: str, patient: Patient) -> dict:
    return success(message, patient=render(PatientView, patient))


def history_view(history: MedicalHistory) -> dict:
    def event(kind: str, record_id: int, title: str, when: date | None) -> dict:
        return {"id": record_id, "title": title, "date": when.isoformat() if when else None, "kind": kind}

    events = [
        *(event("Report", r.id, r.original_filename, r.created_at) for r in history.reports),
        *(event("Consultation", c.id, c.doctor_name, c.consultation_date) for c in history.consultations),
        *(event("Prescription", p.id, p.doctor_name, p.prescribed_date) for p in history.prescriptions),
    ]
    events.sort(key=lambda item: item["date"] or "", reverse=True)
    return {"events": events}
