"""Admin accounts: log in, current admin, change password, log out.

There is no self-registration: the first admin comes from ADMIN_EMAIL /
ADMIN_PASSWORD or ``python -m app.cli create-admin``, and admins add others.
"""

from fastapi import APIRouter

from app.controllers.deps import AdminUser, Credentials, service
from app.core.exceptions import UnauthorizedError
from app.models.admin import AdminLogin, PasswordChange
from app.services.admin_auth_service import AdminAuthService
from app.views.admin import admin_login_view, current_admin_view
from app.views.response import success

router = APIRouter(prefix="/admin/auth", tags=["Admin accounts"])


@router.post("/login")
def login(data: AdminLogin, auth: AdminAuthService = service(AdminAuthService)):
    return admin_login_view(auth.login(data))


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
