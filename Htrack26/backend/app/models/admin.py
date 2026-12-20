"""Admin request models."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.base import RequestModel
from app.models.doctor import _normalize_email
from app.services.access_hours import is_valid_timezone, normalize_windows


class AdminLogin(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class AdminCreate(BaseModel):
    # Not a RequestModel: the password must be kept exactly as typed.
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class CurrentAdmin(BaseModel):
    """The authenticated admin attached to a request."""

    admin_id: int
    expires_at: datetime | None = None  # None: the login never expires
    full_name: str
    email: str


DoctorStatusFilter = Literal["pending", "approved", "rejected", "suspended", "all"]
PatientStatusFilter = Literal["active", "inactive", "all"]


class ReviewNote(RequestModel):
    """Optional note on an approval, suspension or reactivation."""

    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def empty_is_none(cls, value: str | None) -> str | None:
        return value or None


class RequiredNote(RequestModel):
    """Rejections must say why: the doctor is shown this reason."""

    note: str = Field(min_length=3, max_length=1000)


class AccessWindowIn(RequestModel):
    day: int = Field(ge=0, le=6, description="0 = Monday ... 6 = Sunday")
    start: str = Field(min_length=4, max_length=5, examples=["09:00"])
    end: str = Field(min_length=4, max_length=5, examples=["17:00"])


class ScheduleUpdate(RequestModel):
    """Weekly hours in which doctors may open patients' prescriptions and/or medical reports.

    Older clients send only ``enabled``: it then stands for prescription access.
    """

    enabled: bool = True
    prescriptions: bool | None = None
    reports: bool = False
    timezone: str = Field(min_length=1, max_length=64)
    windows: list[AccessWindowIn] = Field(default_factory=list, max_length=70)

    @field_validator("timezone")
    @classmethod
    def known_timezone(cls, value: str) -> str:
        if not is_valid_timezone(value):
            raise ValueError(f'Unknown time zone "{value}".')
        return value

    @model_validator(mode="after")
    def check_windows(self) -> "ScheduleUpdate":
        if self.prescriptions is None:
            self.prescriptions = self.enabled
        self.enabled = self.prescriptions or self.reports
        if self.enabled and not self.windows:
            raise ValueError("Add at least one time window, or turn off both prescription and report access.")
        # Raises ValueError (shown as a 422) for bad times or overlaps.
        normalize_windows([w.model_dump() for w in self.windows])
        return self

    def normalized_windows(self) -> list[dict]:
        return normalize_windows([w.model_dump() for w in self.windows])
