from fastapi import APIRouter, status

from app.controllers.deps import Credentials, CurrentUser, service
from app.core.exceptions import UnauthorizedError
from app.models.patient import PatientAccountCreate, PatientCreate, PatientLogin
from app.services.auth_service import AuthService
from app.services.patient_service import PatientService
from app.views.auth import current_patient_view, login_view
from app.views.patient import history_view, patient_response
from app.views.response import success

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(data: PatientAccountCreate, auth: AuthService = service(AuthService)):
    return patient_response("Patient account created successfully.", auth.register(data))


@router.post("/login")
def login(data: PatientLogin, auth: AuthService = service(AuthService)):
    return login_view(auth.login(data))


@router.get("/me")
def me(current: CurrentUser):
    return current_patient_view(current)


@router.post("/logout")
def logout(credentials: Credentials, auth: AuthService = service(AuthService)):
    if credentials is None:
        raise UnauthorizedError("No active login session.")
    auth.logout(credentials.credentials)
    return success("Logged out successfully.")


@router.put("/profile")
def update_profile(
    data: PatientCreate,
    current: CurrentUser,
    patients: PatientService = service(PatientService),
):
    return patient_response("Patient updated successfully.", patients.update(current.patient_id, data))


@router.get("/history")
def history(current: CurrentUser, patients: PatientService = service(PatientService)):
    return history_view(patients.medical_history(current.patient_id))
