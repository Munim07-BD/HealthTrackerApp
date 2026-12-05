from sqlalchemy import Select, delete, func, or_, select

from app.entities import (
    Admin,
    AdminAuditEntry,
    AdminSession,
    Doctor,
    DoctorSession,
    Patient,
    PrescriptionAccessSchedule,
)
from app.entities.doctor import VERIFICATION_APPROVED, VERIFICATION_PENDING, VERIFICATION_REJECTED
from app.entities.admin import REGISTRATION_PENDING
from app.repositories.base import BaseRepository, Page


def _like(term: str) -> str:
    escaped = term.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


class AdminRepository(BaseRepository[Admin]):
    entity = Admin

    def first_id(self) -> int | None:
        return self.db.scalar(select(Admin.id).order_by(Admin.id).limit(1))

    def count_pending(self) -> int:
        return self.db.scalar(
            select(func.count()).select_from(Admin).where(Admin.registration_status == REGISTRATION_PENDING)
        ) or 0

    def get_by_email(self, email: str) -> Admin | None:
        return self.db.scalar(select(Admin).where(Admin.email == email))

    def all(self) -> list[Admin]:
        return list(self.db.scalars(select(Admin).order_by(Admin.full_name, Admin.id)))

    def count_active(self) -> int:
        return self.db.scalar(select(func.count()).select_from(Admin).where(Admin.is_active.is_(True))) or 0


class AdminSessionRepository(BaseRepository[AdminSession]):
    entity = AdminSession

    def get_with_active_admin(self, token_hash: str) -> tuple[AdminSession, Admin] | None:
        row = self.db.execute(
            select(AdminSession, Admin)
            .join(Admin, Admin.id == AdminSession.admin_id)
            .where(AdminSession.token_hash == token_hash, Admin.is_active.is_(True))
        ).first()
        return (row[0], row[1]) if row else None

    def delete_by_token_hash(self, token_hash: str) -> int:
        return self.db.execute(delete(AdminSession).where(AdminSession.token_hash == token_hash)).rowcount

    def delete_for_admin(self, admin_id: int, keep_token_hash: str | None = None) -> None:
        stmt = delete(AdminSession).where(AdminSession.admin_id == admin_id)
        if keep_token_hash:
            stmt = stmt.where(AdminSession.token_hash != keep_token_hash)
        self.db.execute(stmt)


class AdminAuditRepository(BaseRepository[AdminAuditEntry]):
    entity = AdminAuditEntry

    def record(
        self,
        admin_id: int | None,
        admin_name: str,
        action: str,
        message: str,
        target_type: str | None = None,
        target_id: int | None = None,
    ) -> None:
        """Stage an entry; it is committed with the surrounding unit of work."""
        self.db.add(
            AdminAuditEntry(
                admin_id=admin_id,
                admin_name=admin_name[:120],
                action=action,
                target_type=target_type,
                target_id=target_id,
                message=message[:500],
            )
        )

    def page(
        self, limit: int, offset: int, target_type: str | None = None, target_id: int | None = None
    ) -> Page[AdminAuditEntry]:
        stmt = select(AdminAuditEntry).order_by(AdminAuditEntry.created_at.desc(), AdminAuditEntry.id.desc())
        if target_type:
            stmt = stmt.where(AdminAuditEntry.target_type == target_type)
        if target_id is not None:
            stmt = stmt.where(AdminAuditEntry.target_id == target_id)
        return self.paginate(stmt, limit, offset)


class ScheduleRepository(BaseRepository[PrescriptionAccessSchedule]):
    entity = PrescriptionAccessSchedule

    def for_doctor(self, doctor_id: int) -> PrescriptionAccessSchedule | None:
        return self.db.scalar(
            select(PrescriptionAccessSchedule).where(PrescriptionAccessSchedule.doctor_id == doctor_id)
        )

    def default(self) -> PrescriptionAccessSchedule | None:
        return self.db.scalar(
            select(PrescriptionAccessSchedule)
            .where(PrescriptionAccessSchedule.doctor_id.is_(None))
            .order_by(PrescriptionAccessSchedule.id)
        )

    def by_doctor_ids(self, doctor_ids: list[int]) -> dict[int, PrescriptionAccessSchedule]:
        if not doctor_ids:
            return {}
        rows = self.db.scalars(
            select(PrescriptionAccessSchedule).where(PrescriptionAccessSchedule.doctor_id.in_(doctor_ids))
        )
        return {row.doctor_id: row for row in rows}

    def custom_count(self) -> int:
        return self.db.scalar(
            select(func.count())
            .select_from(PrescriptionAccessSchedule)
            .where(PrescriptionAccessSchedule.doctor_id.is_not(None))
        ) or 0


# Doctor "account status" as the admin sees it: suspended wins over verification.
DOCTOR_SUSPENDED = "suspended"


class AdminDoctorRepository(BaseRepository[Doctor]):
    entity = Doctor

    @staticmethod
    def _status_filter(stmt: Select, status: str) -> Select:
        if status == DOCTOR_SUSPENDED:
            return stmt.where(Doctor.is_active.is_(False))
        if status in (VERIFICATION_PENDING, VERIFICATION_APPROVED, VERIFICATION_REJECTED):
            return stmt.where(Doctor.is_active.is_(True), Doctor.verification_status == status)
        return stmt

    def page(self, status: str, term: str | None, limit: int, offset: int) -> Page[Doctor]:
        # Pending doctors oldest first (a queue); everyone else newest first.
        order = (Doctor.created_at.asc(), Doctor.id.asc()) if status == VERIFICATION_PENDING else (
            Doctor.created_at.desc(), Doctor.id.desc()
        )
        stmt = self._status_filter(select(Doctor), status).order_by(*order)
        if term:
            pattern = _like(term)
            stmt = stmt.where(
                or_(
                    *(
                        column.ilike(pattern, escape="!")
                        for column in (Doctor.full_name, Doctor.email, Doctor.specialty, Doctor.licence_number)
                    )
                )
            )
        return self.paginate(stmt, limit, offset)

    def counts(self) -> dict[str, int]:
        rows = self.db.execute(
            select(Doctor.is_active, Doctor.verification_status, func.count()).group_by(
                Doctor.is_active, Doctor.verification_status
            )
        ).all()
        counts = {VERIFICATION_PENDING: 0, VERIFICATION_APPROVED: 0, VERIFICATION_REJECTED: 0, DOCTOR_SUSPENDED: 0}
        for is_active, status, count in rows:
            key = status if is_active else DOCTOR_SUSPENDED
            counts[key] = counts.get(key, 0) + count
        counts["all"] = sum(counts.values())
        return counts

    def approved_active(self) -> list[Doctor]:
        return list(
            self.db.scalars(
                select(Doctor)
                .where(Doctor.is_active.is_(True), Doctor.verification_status == VERIFICATION_APPROVED)
                .order_by(Doctor.full_name, Doctor.id)
            )
        )

    def delete_sessions(self, doctor_id: int) -> None:
        self.db.execute(delete(DoctorSession).where(DoctorSession.doctor_id == doctor_id))


class AdminPatientRepository(BaseRepository[Patient]):
    entity = Patient

    def page(self, status: str, term: str | None, limit: int, offset: int) -> Page[Patient]:
        stmt = select(Patient).order_by(Patient.id.desc())
        if status == "active":
            stmt = stmt.where(Patient.is_active.is_(True))
        elif status == "inactive":
            stmt = stmt.where(Patient.is_active.is_(False))
        if term:
            pattern = _like(term)
            stmt = stmt.where(
                or_(
                    *(
                        column.ilike(pattern, escape="!")
                        for column in (Patient.full_name, Patient.email, Patient.phone, Patient.patient_code)
                    )
                )
            )
        return self.paginate(stmt, limit, offset)

    def counts(self) -> dict[str, int]:
        rows = self.db.execute(select(Patient.is_active, func.count()).group_by(Patient.is_active)).all()
        active = sum(count for is_active, count in rows if is_active)
        inactive = sum(count for is_active, count in rows if not is_active)
        return {"active": active, "inactive": inactive, "all": active + inactive}
