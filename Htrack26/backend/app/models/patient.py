"""Patient request models.

These don't use RequestModel's automatic trimming, because passwords must be
kept exactly as typed. Text fields are trimmed explicitly instead.
"""

import re
from datetime import date

from pydantic import BaseModel, Field, field_validator

from app.entities.patient import normalize_patient_code

_EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=25)
    date_of_birth: date | None = None

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        value = (value or "").strip().lower()
        if not value:
            return None
        if not _EMAIL_PATTERN.fullmatch(value):
            raise ValueError("Please provide a valid email address.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        return (value or "").strip() or None


class PatientAccountCreate(PatientCreate):
    password: str = Field(min_length=8, max_length=128)


class PatientLogin(BaseModel):
    patient_code: str = Field(min_length=5, max_length=30)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("patient_code")
    @classmethod
    def normalize_patient_code(cls, value: str) -> str:
        return normalize_patient_code(value)
