"""Which hours a doctor may open patients' prescriptions and medical reports in,
and whether that is now. One weekly schedule per doctor; an admin chooses whether
it opens prescriptions, medical reports or both.

A doctor follows their own schedule when an admin set one ("custom"), else the
default schedule ("default"). With neither, prescriptions stay closed ("none").
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import utc_now
from app.entities import PrescriptionAccessSchedule
from app.models.admin import ScheduleUpdate
from app.repositories.admin_repository import ScheduleRepository
from app.services.access_hours import describe, is_valid_timezone, open_state

SOURCE_CUSTOM = "custom"
SOURCE_DEFAULT = "default"
SOURCE_NONE = "none"

PRESCRIPTIONS = "prescriptions"
REPORTS = "reports"
_NOUN = {PRESCRIPTIONS: "Prescriptions", REPORTS: "Medical reports"}


def default_timezone() -> str:
    return settings.default_timezone if is_valid_timezone(settings.default_timezone) else "UTC"


@dataclass(frozen=True)
class ResolvedSchedule:
    source: str
    enabled: bool
    prescriptions: bool
    reports: bool
    timezone: str
    windows: list[dict]
    open_now: bool
    opens_at: datetime | None
    closes_at: datetime | None
    updated_at: datetime | None

    @property
    def summary(self) -> str:
        if self.source == SOURCE_NONE:
            return "No hours set"
        if not self.enabled:
            return "No prescription or report access"
        return f"{self.covers}: {describe(self.windows)} ({self.timezone})"

    @property
    def covers(self) -> str:
        if self.prescriptions and self.reports:
            return "Prescriptions and reports"
        return "Prescriptions only" if self.prescriptions else "Reports only"

    def allows(self, kind: str) -> bool:
        return self.enabled and (self.prescriptions if kind == PRESCRIPTIONS else self.reports)

    def open_for(self, kind: str) -> bool:
        return self.open_now and self.allows(kind)

    @property
    def closed_message(self) -> str:
        return self.closed_message_for(PRESCRIPTIONS)

    def closed_message_for(self, kind: str) -> str:
        """Why a doctor can't open prescriptions (or medical reports) right now."""
        what = _NOUN[kind].lower()
        if self.source == SOURCE_NONE:
            return f"An admin has not set access hours for {what} for you yet."
        if not self.allows(kind):
            return f"An admin has not given your account access to patients' {what}."
        return f"{_NOUN[kind]} can only be opened during your access hours: {describe(self.windows)} ({self.timezone})."


class PrescriptionAccessService:
    def __init__(self, db: Session):
        self.db = db
        self.schedules = ScheduleRepository(db)

    # --- reading ------------------------------------------------------------

    def resolve(self, doctor_id: int, now: datetime | None = None) -> ResolvedSchedule:
        return self.resolve_from(self.schedules.for_doctor(doctor_id), self.schedules.default(), now)

    def resolve_default(self, now: datetime | None = None) -> ResolvedSchedule:
        return self.resolve_from(None, self.schedules.default(), now)

    @staticmethod
    def resolve_from(
        custom: PrescriptionAccessSchedule | None,
        default: PrescriptionAccessSchedule | None,
        now: datetime | None = None,
    ) -> ResolvedSchedule:
        """Resolve with already-loaded rows (lets list pages avoid one query per doctor)."""
        row, source = (custom, SOURCE_CUSTOM) if custom else (default, SOURCE_DEFAULT if default else SOURCE_NONE)
        if row is None:
            return ResolvedSchedule(SOURCE_NONE, False, False, False, default_timezone(), [], False, None, None, None)
        windows = list(row.windows or [])
        state = open_state(windows, row.timezone, now or utc_now(), enabled=row.enabled)
        return ResolvedSchedule(
            source=source,
            enabled=row.enabled,
            prescriptions=row.enabled and row.prescriptions is not False,
            reports=row.enabled and bool(row.reports),
            timezone=row.timezone,
            windows=windows,
            open_now=state.open_now,
            opens_at=state.opens_at,
            closes_at=state.closes_at,
            updated_at=row.updated_at,
        )

    def default_row(self) -> PrescriptionAccessSchedule | None:
        return self.schedules.default()

    def custom_rows(self, doctor_ids: list[int]) -> dict[int, PrescriptionAccessSchedule]:
        return self.schedules.by_doctor_ids(doctor_ids)

    # --- changing (callers commit) ---

    def set_custom(self, doctor_id: int, data: ScheduleUpdate, admin_id: int | None) -> None:
        row = self.schedules.for_doctor(doctor_id) or PrescriptionAccessSchedule(doctor_id=doctor_id)
        self._apply(row, data, admin_id)

    def clear_custom(self, doctor_id: int) -> bool:
        row = self.schedules.for_doctor(doctor_id)
        if row is None:
            return False
        self.db.delete(row)
        return True

    def set_default(self, data: ScheduleUpdate, admin_id: int | None) -> None:
        self._apply(self.schedules.default() or PrescriptionAccessSchedule(doctor_id=None), data, admin_id)

    def clear_default(self) -> bool:
        row = self.schedules.default()
        if row is None:
            return False
        self.db.delete(row)
        return True

    def _apply(self, row: PrescriptionAccessSchedule, data: ScheduleUpdate, admin_id: int | None) -> None:
        row.enabled = data.enabled
        row.prescriptions = bool(data.prescriptions)
        row.reports = data.reports
        row.timezone = data.timezone
        row.windows = data.normalized_windows()
        row.updated_at = utc_now()
        row.updated_by_admin_id = admin_id
        self.db.add(row)
        self.db.flush()
