from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

# A doctor can log in while pending, but sees patient data only once approved.
VERIFICATION_PENDING = "pending"
VERIFICATION_APPROVED = "approved"
VERIFICATION_REJECTED = "rejected"


class Doctor(TimestampMixin, Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    phone: Mapped[str | None] = mapped_column(String(25))
    specialty: Mapped[str] = mapped_column(String(60))
    licence_number: Mapped[str] = mapped_column(String(60))
    password_hash: Mapped[str] = mapped_column(String(255))
    verification_status: Mapped[str] = mapped_column(String(20), default=VERIFICATION_PENDING)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Set by an admin: the reason for a rejection or suspension, shown to the doctor.
    verification_note: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def is_verified(self) -> bool:
        return self.verification_status == VERIFICATION_APPROVED


class DoctorSession(TimestampMixin, Base):
    """A doctor login session. Only the SHA-256 hash of the bearer token is stored."""

    __tablename__ = "doctor_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)  # NULL: never expires
