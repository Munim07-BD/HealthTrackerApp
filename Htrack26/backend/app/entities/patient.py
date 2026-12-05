import re
from datetime import date

from sqlalchemy import Date, String, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

PATIENT_CODE_PREFIX = "HT26-"
_CODE_PATTERN = re.compile(r"^HT26-?0*(\d+)$")


def format_patient_code(number: int) -> str:
    """HT26-01 ... HT26-99, then HT26-100 ... HT26-999, then HT26-1000, and so on."""
    return f"{PATIENT_CODE_PREFIX}{number:02d}"


def normalize_patient_code(value: str) -> str:
    """Accept any spelling of a Patient ID, including the old long form.

    "ht26-1", "HT26-01" and "HT26-000001" all become "HT26-01".
    """
    value = value.strip().upper()
    match = _CODE_PATTERN.match(value)
    return format_patient_code(int(match[1])) if match else value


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
        """Derive the public Patient ID (e.g. HT26-01) from the primary key."""
        self.patient_code = format_patient_code(self.id)
