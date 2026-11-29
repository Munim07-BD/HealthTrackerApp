from datetime import date

from sqlalchemy import Date, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

PATIENT_CODE_PREFIX = "HT26-"


class Patient(TimestampMixin, Base):
    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_code: Mapped[str | None] = mapped_column(String(20), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    phone: Mapped[str | None] = mapped_column(String(25))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

    def assign_patient_code(self) -> None:
        """Derive the public Patient ID (e.g. HT26-000001) from the primary key."""
        self.patient_code = f"{PATIENT_CODE_PREFIX}{self.id:06d}"
