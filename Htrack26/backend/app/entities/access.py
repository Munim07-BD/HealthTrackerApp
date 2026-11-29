"""Patient-controlled doctor access: grants, private doctor notes and the access log."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, patient_fk

# Grant kinds
KIND_DIRECT = "direct"        # the patient shared with a doctor
KIND_COLLEAGUE = "colleague"  # a doctor brought a colleague into the case
KIND_REFERRAL = "referral"    # a doctor referred the patient; needs patient approval

# Stored grant statuses ("expired" is never stored: it is derived from expires_at)
STATUS_PENDING = "pending"
STATUS_ACTIVE = "active"
STATUS_REVOKED = "revoked"
STATUS_DECLINED = "declined"


def _doctor_fk(nullable: bool = False) -> Mapped:
    return mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"), index=True, nullable=nullable
    )


class AccessGrant(TimestampMixin, Base):
    """Lets one doctor see some of a patient's tests until ``expires_at``.

    Colleague and referral grants hang off the grant of the doctor who created
    them (``parent_grant_id``). They are only valid while that parent is, and
    never cover more tests or a longer time than the parent.
    """

    __tablename__ = "access_grants"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = patient_fk()
    doctor_id: Mapped[int] = _doctor_fk()
    kind: Mapped[str] = mapped_column(String(20), default=KIND_DIRECT)
    status: Mapped[str] = mapped_column(String(20), default=STATUS_ACTIVE)
    test_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    parent_grant_id: Mapped[int | None] = mapped_column(
        ForeignKey("access_grants.id", ondelete="CASCADE"), index=True
    )
    added_by_doctor_id: Mapped[int | None] = _doctor_fk(nullable=True)
    reason: Mapped[str | None] = mapped_column(Text)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DoctorNote(TimestampMixin, Base):
    """A doctor's private note about a patient's test. Never shown to anyone else."""

    __tablename__ = "doctor_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = _doctor_fk()
    patient_id: Mapped[int] = patient_fk()
    test_name: Mapped[str] = mapped_column(String(100))
    note: Mapped[str] = mapped_column(Text)


class AccessLogEntry(TimestampMixin, Base):
    """Append-only record of every access to, or sharing change on, a patient's data."""

    __tablename__ = "access_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = patient_fk()
    actor: Mapped[str] = mapped_column(String(20))  # "doctor" | "patient" | "system"
    message: Mapped[str] = mapped_column(String(300))
