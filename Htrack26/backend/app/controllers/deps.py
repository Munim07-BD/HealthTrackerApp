"""Reusable FastAPI dependencies for controllers."""

from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.db.session import get_db
from app.entities.doctor import VERIFICATION_APPROVED
from app.models.admin import CurrentAdmin
from app.models.auth import CurrentPatient
from app.models.doctor import CurrentDoctor
from app.services.admin_auth_service import AdminAuthService
from app.services.auth_service import AuthService
from app.services.doctor_auth_service import DoctorAuthService

DbSession = Annotated[Session, Depends(get_db)]

_bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def service[S](service_cls: type[S]) -> Any:
    """Inject ``service_cls`` built with the request's DB session.

    Usage: ``consultations: ConsultationService = service(ConsultationService)``
    """

    def provide(db: DbSession) -> S:
        return service_cls(db)

    return Depends(provide)


# --- authentication ---------------------------------------------------------

def get_current_patient(db: DbSession, credentials: Credentials) -> CurrentPatient:
    if credentials is None:
        raise UnauthorizedError("Please log in to continue.")
    return AuthService(db).authenticate(credentials.credentials)


CurrentUser = Annotated[CurrentPatient, Depends(get_current_patient)]


def get_owned_patient_id(patient_id: int, current: CurrentUser) -> int:
    """Path ``{patient_id}`` that must belong to the logged-in patient."""
    if patient_id != current.patient_id:
        raise ForbiddenError("You are not allowed to access another patient's records.")
    return patient_id


OwnedPatientId = Annotated[int, Depends(get_owned_patient_id)]


def get_current_doctor(db: DbSession, credentials: Credentials) -> CurrentDoctor:
    if credentials is None:
        raise UnauthorizedError("Please log in to continue.")
    return DoctorAuthService(db).authenticate(credentials.credentials)


CurrentDoctorUser = Annotated[CurrentDoctor, Depends(get_current_doctor)]


def get_verified_doctor(current: CurrentDoctorUser) -> CurrentDoctor:
    """A logged-in doctor whose licence an admin has approved."""
    if current.verification_status != VERIFICATION_APPROVED:
        raise ForbiddenError("Your doctor account is waiting for verification.")
    return current


VerifiedDoctor = Annotated[CurrentDoctor, Depends(get_verified_doctor)]


def get_current_admin(db: DbSession, credentials: Credentials) -> CurrentAdmin:
    if credentials is None:
        raise UnauthorizedError("Please log in to continue.")
    return AdminAuthService(db).authenticate(credentials.credentials)


AdminUser = Annotated[CurrentAdmin, Depends(get_current_admin)]


# --- pagination -------------------------------------------------------------

@dataclass(frozen=True)
class Pagination:
    limit: int
    offset: int


def get_pagination(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Pagination:
    return Pagination(limit=limit, offset=offset)


PageQuery = Annotated[Pagination, Depends(get_pagination)]
