"""Doctor account and doctor-access request models."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.base import RequestModel
from app.models.patient import _EMAIL_PATTERN

SPECIALTIES = (
    "General medicine",
    "Cardiology",
    "Dermatology",
    "Endocrinology",
    "Gastroenterology",
    "Haematology",
    "Nephrology",
    "Neurology",
    "Oncology",
    "Paediatrics",
    "Pulmonology",
    "Other",
)
Specialty = Literal[SPECIALTIES]


def _normalize_email(value: str) -> str:
    value = value.strip().lower()
    if not _EMAIL_PATTERN.fullmatch(value):
        raise ValueError("Please provide a valid email address.")
    return value


class DoctorAccountCreate(BaseModel):
    # Not a RequestModel: the password must be kept exactly as typed.
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    phone: str | None = Field(default=None, max_length=25)
    specialty: Specialty
    licence_number: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name", "licence_number")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("This field is too short.")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class DoctorLogin(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class CurrentDoctor(BaseModel):
    """The authenticated doctor attached to a request."""

    doctor_id: int
    expires_at: datetime | None = None  # None: the login never expires
    full_name: str
    email: str
    phone: str | None
    specialty: str
    licence_number: str
    verification_status: str
    verification_note: str | None = None


# --- sharing ------------------------------------------------------------------

class GrantCreate(RequestModel):
    """A patient shares some tests with a doctor for 1, 7 or 30 days."""

    doctor_id: int = Field(gt=0)
    test_names: list[str] = Field(min_length=1, max_length=50)
    duration_days: Literal[1, 7, 30]

    @field_validator("test_names")
    @classmethod
    def unique_names(cls, value: list[str]) -> list[str]:
        names = list(dict.fromkeys(name.strip() for name in value if name.strip()))
        if not names:
            raise ValueError("Choose at least one test to share.")
        return names


class ColleagueAdd(RequestModel):
    doctor_id: int = Field(gt=0)


class ReferralCreate(RequestModel):
    doctor_id: int = Field(gt=0)
    reason: str = Field(min_length=3, max_length=1000)


class NoteCreate(RequestModel):
    test_name: str = Field(min_length=1, max_length=100)
    note: str = Field(min_length=1, max_length=2000)
