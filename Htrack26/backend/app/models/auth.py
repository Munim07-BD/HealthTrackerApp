from datetime import date, datetime

from pydantic import BaseModel


class CurrentPatient(BaseModel):
    """The authenticated patient attached to a request."""

    patient_id: int
    expires_at: datetime | None = None  # None: the login never expires
    patient_code: str | None
    full_name: str
    email: str | None
    phone: str | None
    date_of_birth: date | None
