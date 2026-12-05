"""Admin accounts: log in, sessions, password changes and creating admins."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequestError, ConflictError, ForbiddenError, UnauthorizedError, ensure_found
from app.core.security import as_utc, generate_token, hash_password, hash_token, utc_now, verify_password
from app.entities import Admin, AdminSession
from app.entities.admin import REGISTRATION_PENDING, REGISTRATION_REJECTED
from app.models.admin import AdminCreate, AdminLogin, CurrentAdmin, PasswordChange
from app.repositories.admin_repository import AdminAuditRepository, AdminRepository, AdminSessionRepository

# Who the audit log names for changes made outside the app.
SYSTEM_ACTOR = "System"
CLI_ACTOR = "Command line"


@dataclass(frozen=True)
class AdminLoginResult:
    access_token: str
    expires_at: datetime
    admin: Admin


class AdminAuthService:
    def __init__(self, db: Session):
        self.db = db
        self.admins = AdminRepository(db)
        self.sessions = AdminSessionRepository(db)
        self.audit = AdminAuditRepository(db)

    # --- sessions -----------------------------------------------------------

    def login(self, data: AdminLogin) -> AdminLoginResult:
        admin = self.admins.get_by_email(data.email)
        if not (admin and verify_password(data.password, admin.password_hash)):
            raise UnauthorizedError("Invalid email or password.")
        if admin.registration_status == REGISTRATION_PENDING:
            raise ForbiddenError("Your registration is waiting for approval.")
        if admin.registration_status == REGISTRATION_REJECTED:
            raise ForbiddenError("Your registration was rejected.")
        if not admin.is_active:
            raise ForbiddenError("This admin account has been deactivated.")

        token = generate_token()
        expires_at = utc_now() + timedelta(days=settings.session_days)
        admin.last_login_at = utc_now()
        self.sessions.save(AdminSession(admin_id=admin.id, token_hash=hash_token(token), expires_at=expires_at))
        self.db.refresh(admin)
        return AdminLoginResult(access_token=token, expires_at=expires_at, admin=admin)

    def authenticate(self, token: str) -> CurrentAdmin:
        found = self.sessions.get_with_active_admin(hash_token(token))
        if found is None:
            raise UnauthorizedError("Invalid login session.")

        session, admin = found
        expires_at = as_utc(session.expires_at)
        if expires_at <= utc_now():
            raise UnauthorizedError("Session expired. Please log in again.")
        return CurrentAdmin(admin_id=admin.id, expires_at=expires_at, full_name=admin.full_name, email=admin.email)

    def logout(self, token: str) -> None:
        if self.sessions.delete_by_token_hash(hash_token(token)) == 0:
            raise UnauthorizedError("Invalid or expired session.")
        self.db.commit()

    def change_password(self, current: CurrentAdmin, token: str, data: PasswordChange) -> None:
        admin = ensure_found(self.admins.get(current.admin_id), "Admin not found.")
        if not verify_password(data.current_password, admin.password_hash):
            raise BadRequestError("Your current password is not correct.")
        if data.current_password == data.new_password:
            raise BadRequestError("Choose a new password that is different from the current one.")
        admin.password_hash = hash_password(data.new_password)
        # Log out every other device, keep this one.
        self.sessions.delete_for_admin(admin.id, keep_token_hash=hash_token(token))
        self.audit.record(admin.id, admin.full_name, "password_changed", "Changed their password.", "admin", admin.id)
        self.db.commit()

    # --- accounts -----------------------------------------------------------

    def register(self, data: AdminCreate) -> Admin:
        # Serialize the empty-table check and insert, including across API workers.
        if self.db.get_bind().dialect.name == "sqlite":
            self.db.execute(text("BEGIN IMMEDIATE"))
        else:
            self.db.execute(text("LOCK TABLE admins IN SHARE ROW EXCLUSIVE MODE"))
        pending = self.admins.first_id() is not None
        return self.create(data, created_by="App registration", pending=pending)

    def create(
        self, data: AdminCreate, created_by: str = CLI_ACTOR, created_by_id: int | None = None, *, pending: bool = False
    ) -> Admin:
        admin = Admin(
            full_name=data.full_name, email=data.email, password_hash=hash_password(data.password),
            is_active=not pending, registration_status=REGISTRATION_PENDING if pending else None,
        )
        try:
            self.admins.add(admin)
        except IntegrityError:
            self.db.rollback()
            raise ConflictError("An admin account with this email already exists.")
        self.audit.record(
            created_by_id, created_by, "admin_requested" if pending else "admin_created",
            f"{admin.full_name} <{admin.email}> " + ("requested admin access." if pending else "was added as an admin."),
            "admin", admin.id,
        )
        self.db.commit()
        self.db.refresh(admin)
        return admin

    def ensure_admin(self, email: str, password: str, full_name: str) -> Admin | None:
        """Create the start-up admin from settings unless that email already exists."""
        data = AdminCreate(full_name=full_name, email=email, password=password)
        if self.admins.get_by_email(data.email) is not None:
            return None
        return self.create(data, created_by=SYSTEM_ACTOR)

    def set_password(self, email: str, password: str) -> Admin:
        """Reset an admin's password from the command line (also logs them out everywhere)."""
        admin = ensure_found(self.admins.get_by_email(email.strip().lower()), f"No admin account with email {email}.")
        if admin.registration_status:
            raise ForbiddenError("Only the first admin can approve this registration in the app.")
        if len(password) < 8:
            raise BadRequestError("Password must be at least 8 characters.")
        admin.password_hash = hash_password(password)
        admin.is_active = True
        self.sessions.delete_for_admin(admin.id)
        self.audit.record(None, CLI_ACTOR, "password_reset", f"Reset the password of {admin.full_name}.", "admin", admin.id)
        self.db.commit()
        return admin
