from app.models.auth import CurrentPatient
from app.services.auth_service import LoginResult
from app.views.patient import PatientView
from app.views.response import render, success


def login_view(result: LoginResult) -> dict:
    return success(
        "Login successful.",
        access_token=result.access_token,
        token_type="bearer",
        expires_at=result.expires_at.isoformat() if result.expires_at else None,
        patient=render(PatientView, result.patient, exclude={"created_at"}),
    )


def current_patient_view(patient: CurrentPatient) -> dict:
    return success(patient=patient.model_dump(mode="json"))
