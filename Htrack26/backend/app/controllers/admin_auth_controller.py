"""Admin registration and session management."""

from fastapi import APIRouter, Request

from app.controllers.deps import AdminUser, Credentials, service
from app.core.exceptions import UnauthorizedError
from app.core.rate_limit import guarded_login
from app.models.admin import AdminCreate, AdminLogin, PasswordChange
from app.services.admin_auth_service import AdminAuthService
from app.views.admin import admin_login_view, current_admin_view
from app.views.response import success

router = APIRouter(prefix="/admin/auth", tags=["Admin accounts"])


@router.post("/register", status_code=201)
def register(data: AdminCreate, auth: AdminAuthService = service(AdminAuthService)):
    admin = auth.register(data)
    if admin.registration_status:
        return success("Registration submitted. The first admin must approve it before you can sign in.", pending=True)
    return success("Admin account created. You can now sign in.", pending=False)


@router.post("/login")
def login(request: Request, data: AdminLogin, auth: AdminAuthService = service(AdminAuthService)):
    return admin_login_view(guarded_login(request, "admin", data.email, lambda: auth.login(data)))


@router.get("/me")
def me(current: AdminUser):
    return current_admin_view(current)


@router.put("/password")
def change_password(
    data: PasswordChange,
    current: AdminUser,
    credentials: Credentials,
    auth: AdminAuthService = service(AdminAuthService),
):
    auth.change_password(current, credentials.credentials, data)
    return success("Password changed. Other devices have been logged out.")


@router.post("/logout")
def logout(credentials: Credentials, auth: AdminAuthService = service(AdminAuthService)):
    if credentials is None:
        raise UnauthorizedError("No active login session.")
    auth.logout(credentials.credentials)
    return success("Logged out successfully.")
