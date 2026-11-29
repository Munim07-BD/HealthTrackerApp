"""Declarative base and reusable column helpers for entities."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


def patient_fk() -> Mapped[int]:
    """Indexed foreign key to patients.id that cascades on delete."""
    return mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
