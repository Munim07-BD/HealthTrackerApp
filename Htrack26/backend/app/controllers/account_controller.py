"""Self-service account actions: terms, password changes and (patients) deleting the account."""

from fastapi import APIRouter, Request

from app.controllers.deps import Credentials, CurrentDoctorUser, CurrentUser, service
from app.core.rate_limit import account_deletion, guarded_login, limit
from app.models.account import AccountDeletion, TermsAccept
from app.models.admin import PasswordChange
from app.services.account_service import AccountService
from app.views.response import success

router = APIRouter(tags=["Account"])

PASSWORD_CHANGED = "Password changed. Other devices have been logged out."


def _change_password(request: Request, accounts: AccountService, role: str, account_id: int,
                     token: str, data: PasswordChange) -> dict:
    guarded_login(
        request, f"{role}-password", str(account_id),
        lambda: accounts.change_password(role, account_id, token, data),
    )
    return success(PASSWORD_CHANGED)


# --- patient -------------------------------------------------------------------------

@router.get("/auth/terms")
def patient_terms(current: CurrentUser, accounts: AccountService = service(AccountService)):
    return success(**accounts.terms_status("patient", current.patient_id))


@router.post("/auth/terms")
def patient_accept_terms(data: TermsAccept, current: CurrentUser,
                         accounts: AccountService = service(AccountService)):
    return success("Thank you.", **accounts.accept_terms("patient", current.patient_id, data.version))


@router.put("/auth/password")
def patient_change_password(request: Request, data: PasswordChange, current: CurrentUser,
                            credentials: Credentials, accounts: AccountService = service(AccountService)):
    return _change_password(request, accounts, "patient", current.patient_id, credentials.credentials, data)


@router.post("/auth/delete-account")
def delete_patient_account(request: Request, data: AccountDeletion, current: CurrentUser,
                           accounts: AccountService = service(AccountService)):
    """Permanently delete the logged-in patient's account, files and all data."""
    limit(account_deletion, str(current.patient_id))
    removed = guarded_login(
        request, "patient-delete", str(current.patient_id),
        lambda: accounts.delete_patient(current.patient_id, data.password),
    )
    return success("Your account and all of its data have been deleted.", deleted=True, files_removed=removed)


# --- doctor --------------------------------------------------------------------------

@router.get("/doctor/terms")
def doctor_terms(current: CurrentDoctorUser, accounts: AccountService = service(AccountService)):
    return success(**accounts.terms_status("doctor", current.doctor_id))


@router.post("/doctor/terms")
def doctor_accept_terms(data: TermsAccept, current: CurrentDoctorUser,
                        accounts: AccountService = service(AccountService)):
    return success("Thank you.", **accounts.accept_terms("doctor", current.doctor_id, data.version))


@router.put("/doctor/auth/password")
def doctor_change_password(request: Request, data: PasswordChange, current: CurrentDoctorUser,
                           credentials: Credentials, accounts: AccountService = service(AccountService)):
    return _change_password(request, accounts, "doctor", current.doctor_id, credentials.credentials, data)
