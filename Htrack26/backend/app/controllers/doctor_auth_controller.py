"""Doctor accounts: register (pending verification), log in, current doctor, log out."""

from fastapi import APIRouter, Request, status

from app.controllers.deps import Credentials, CurrentDoctorUser, service
from app.core.exceptions import UnauthorizedError
from app.core.rate_limit import guarded_login
from app.models.doctor import SPECIALTIES, DoctorAccountCreate, DoctorLogin
from app.services.doctor_auth_service import DoctorAuthService
from app.views.doctor import current_doctor_view, doctor_login_view, doctor_response
from app.views.response import success

router = APIRouter(prefix="/doctor/auth", tags=["Doctor accounts"])


@router.get("/specialties")
def specialties():
    return success(specialties=list(SPECIALTIES))


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(data: DoctorAccountCreate, auth: DoctorAuthService = service(DoctorAuthService)):
    return doctor_response(
        "Doctor account created. An admin will verify your licence before you can see patient data.",
        auth.register(data),
    )


@router.post("/login")
def login(request: Request, data: DoctorLogin, auth: DoctorAuthService = service(DoctorAuthService)):
    return doctor_login_view(guarded_login(request, "doctor", data.email, lambda: auth.login(data)))


@router.get("/me")
def me(current: CurrentDoctorUser):
    return current_doctor_view(current)


@router.post("/logout")
def logout(credentials: Credentials, auth: DoctorAuthService = service(DoctorAuthService)):
    if credentials is None:
        raise UnauthorizedError("No active login session.")
    auth.logout(credentials.credentials)
    return success("Logged out successfully.")
