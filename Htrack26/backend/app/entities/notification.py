"""In-app notifications for patients and doctors (trend alerts, sharing, referrals)."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

# Notification kinds
KIND_TREND_ALERT = "trend_alert"
KIND_REFERRAL = "referral"
KIND_CARE_TEAM = "care_team"
KIND_SHARED = "shared"


class Notification(TimestampMixin, Base):
    """One message for one recipient: exactly one of patient_id / doctor_id is set."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int | None] = mapped_column(
        ForeignKey("patients.id", ondelete="CASCADE"), index=True
    )
    doctor_id: Mapped[int | None] = mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(150))
    message: Mapped[str] = mapped_column(String(500))
    # App route to open, e.g. "/trends" or "/doctor/patients/3".
    link: Mapped[str | None] = mapped_column(String(200))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
