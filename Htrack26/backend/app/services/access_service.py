"""Works out whether doctor access grants are in force right now.

A grant's stored status is only part of the answer: it may have expired, and a
colleague/referral grant also ends when the grant it hangs off ends. Everything
that needs "can this doctor see this patient's data?" goes through here.
"""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.security import as_utc, utc_now
from app.entities import AccessGrant, Doctor, Patient
from app.entities.access import (
    STATUS_ACTIVE,
    STATUS_DECLINED,
    STATUS_PENDING,
    STATUS_REVOKED,
)

# Derived statuses, on top of the stored ones
STATUS_EXPIRED = "expired"
STATUS_ENDED = "ended"  # the doctor this access came through no longer has access

_MAX_CHAIN = 10


def doctor_display_name(doctor: Doctor | None) -> str:
    if doctor is None:
        return "A doctor"
    name = doctor.full_name
    return name if name.lower().startswith("dr") else f"Dr. {name}"


@dataclass(frozen=True)
class EffectiveGrant:
    grant: AccessGrant
    status: str
    expires_at: datetime
    test_names: list[str]

    @property
    def is_active(self) -> bool:
        return self.status == STATUS_ACTIVE


@dataclass(frozen=True)
class GrantInfo:
    """An effective grant plus the people it involves, ready for a view."""

    effective: EffectiveGrant
    doctor: Doctor | None
    added_by: Doctor | None
    patient: Patient | None


@dataclass(frozen=True)
class DoctorAccess:
    """Everything one doctor may currently see for one patient."""

    test_names: list[str]
    expires_at: datetime
    grants: list[EffectiveGrant]

    def best_grant(self) -> EffectiveGrant:
        """The grant to hang colleague/referral grants off: the one lasting longest."""
        return max(self.grants, key=lambda g: (g.expires_at, len(g.test_names)))


class AccessResolver:
    def __init__(self, db: Session):
        self.db = db

    def resolve(self, grant: AccessGrant, _depth: int = 0) -> EffectiveGrant:
        expires_at = as_utc(grant.expires_at)
        tests = list(grant.test_names or [])

        if grant.status in (STATUS_REVOKED, STATUS_DECLINED):
            return EffectiveGrant(grant, grant.status, expires_at, tests)

        if grant.parent_grant_id is not None:
            parent = self.db.get(AccessGrant, grant.parent_grant_id)
            if parent is None or _depth >= _MAX_CHAIN:
                return EffectiveGrant(grant, STATUS_ENDED, expires_at, tests)
            parent_effective = self.resolve(parent, _depth + 1)
            if not parent_effective.is_active:
                return EffectiveGrant(grant, STATUS_ENDED, min(expires_at, parent_effective.expires_at), tests)
            expires_at = min(expires_at, parent_effective.expires_at)
            tests = [name for name in tests if name in parent_effective.test_names]

        if expires_at <= utc_now():
            return EffectiveGrant(grant, STATUS_EXPIRED, expires_at, tests)
        if grant.status == STATUS_PENDING:
            return EffectiveGrant(grant, STATUS_PENDING, expires_at, tests)
        if not tests:
            return EffectiveGrant(grant, STATUS_ENDED, expires_at, tests)
        return EffectiveGrant(grant, STATUS_ACTIVE, expires_at, tests)

    def describe(self, grant: AccessGrant) -> GrantInfo:
        return GrantInfo(
            effective=self.resolve(grant),
            doctor=self.db.get(Doctor, grant.doctor_id),
            added_by=self.db.get(Doctor, grant.added_by_doctor_id) if grant.added_by_doctor_id else None,
            patient=self.db.get(Patient, grant.patient_id),
        )

    @staticmethod
    def combine(effective_grants: list[EffectiveGrant]) -> DoctorAccess | None:
        active = [g for g in effective_grants if g.is_active]
        if not active:
            return None
        tests: list[str] = []
        for grant in active:
            tests.extend(name for name in grant.test_names if name not in tests)
        return DoctorAccess(tests, max(g.expires_at for g in active), active)
