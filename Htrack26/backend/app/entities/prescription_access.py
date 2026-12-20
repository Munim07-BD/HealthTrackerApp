"""When doctors may open patients' saved prescriptions and medical reports, as set by an admin."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class PrescriptionAccessSchedule(TimestampMixin, Base):
    """Weekly hours in which a doctor may view prescriptions and/or medical reports.

    The row with ``doctor_id = NULL`` is the default for every doctor without
    their own row. ``windows`` is a list of ``{"day": 0-6 (Mon-Sun),
    "start": "HH:MM", "end": "HH:MM"}`` in ``timezone``; ``end`` may be "24:00".
    ``prescriptions`` and ``reports`` say what the hours open; ``enabled`` is
    False when neither is allowed.
    """

    __tablename__ = "prescription_access_schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int | None] = mapped_column(
        ForeignKey("doctors.id", ondelete="CASCADE"), unique=True, index=True
    )
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())
    prescriptions: Mapped[bool] = mapped_column(default=True, server_default=true())
    reports: Mapped[bool] = mapped_column(default=False, server_default=false())
    timezone: Mapped[str] = mapped_column(String(64))
    windows: Mapped[list[dict]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("admins.id", ondelete="SET NULL")
    )
