from sqlalchemy import Select, delete, or_, select

from app.entities import AccessGrant, AccessLogEntry, Doctor, DoctorNote, DoctorSession
from app.entities.doctor import VERIFICATION_APPROVED
from app.repositories.base import BaseRepository


def _like(term: str) -> str:
    escaped = term.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


class DoctorRepository(BaseRepository[Doctor]):
    entity = Doctor

    def get_by_email(self, email: str) -> Doctor | None:
        return self.db.scalar(select(Doctor).where(Doctor.email == email))

    def get_verified(self, doctor_id: int) -> Doctor | None:
        return self.db.scalar(self._verified().where(Doctor.id == doctor_id))

    def search_verified(
        self, term: str | None, specialty: str | None, exclude_id: int | None = None, limit: int = 50
    ) -> list[Doctor]:
        stmt = self._verified().order_by(Doctor.full_name)
        if term:
            pattern = _like(term)
            stmt = stmt.where(
                or_(Doctor.full_name.ilike(pattern, escape="!"), Doctor.specialty.ilike(pattern, escape="!"))
            )
        if specialty:
            stmt = stmt.where(Doctor.specialty == specialty)
        if exclude_id is not None:
            stmt = stmt.where(Doctor.id != exclude_id)
        return list(self.db.scalars(stmt.limit(limit)))

    def all(self) -> list[Doctor]:
        return list(self.db.scalars(select(Doctor).order_by(Doctor.id)))

    @staticmethod
    def _verified() -> Select:
        return select(Doctor).where(
            Doctor.is_active.is_(True), Doctor.verification_status == VERIFICATION_APPROVED
        )


class DoctorSessionRepository(BaseRepository[DoctorSession]):
    entity = DoctorSession

    def get_with_active_doctor(self, token_hash: str) -> tuple[DoctorSession, Doctor] | None:
        row = self.db.execute(
            select(DoctorSession, Doctor)
            .join(Doctor, Doctor.id == DoctorSession.doctor_id)
            .where(DoctorSession.token_hash == token_hash, Doctor.is_active.is_(True))
        ).first()
        return (row[0], row[1]) if row else None

    def delete_by_token_hash(self, token_hash: str) -> int:
        return self.db.execute(delete(DoctorSession).where(DoctorSession.token_hash == token_hash)).rowcount


class AccessGrantRepository(BaseRepository[AccessGrant]):
    entity = AccessGrant
    default_order = (AccessGrant.created_at.desc(), AccessGrant.id.desc())

    def for_doctor(self, doctor_id: int, patient_id: int | None = None) -> list[AccessGrant]:
        """Grants given to a doctor that may still be in force (active or pending)."""
        stmt = select(AccessGrant).where(AccessGrant.doctor_id == doctor_id)
        if patient_id is not None:
            stmt = stmt.where(AccessGrant.patient_id == patient_id)
        return list(self.db.scalars(stmt.order_by(*self.default_order)))

    def for_patient_and_doctor(self, patient_id: int, doctor_id: int, kind: str) -> list[AccessGrant]:
        return list(
            self.db.scalars(
                select(AccessGrant).where(
                    AccessGrant.patient_id == patient_id,
                    AccessGrant.doctor_id == doctor_id,
                    AccessGrant.kind == kind,
                )
            )
        )

    def created_by(self, doctor_id: int, kind: str) -> list[AccessGrant]:
        return list(
            self.db.scalars(
                select(AccessGrant)
                .where(AccessGrant.added_by_doctor_id == doctor_id, AccessGrant.kind == kind)
                .order_by(*self.default_order)
            )
        )


class DoctorNoteRepository(BaseRepository[DoctorNote]):
    entity = DoctorNote

    def for_test(self, doctor_id: int, patient_id: int, test_name: str) -> list[DoctorNote]:
        return list(
            self.db.scalars(
                select(DoctorNote)
                .where(
                    DoctorNote.doctor_id == doctor_id,
                    DoctorNote.patient_id == patient_id,
                    DoctorNote.test_name == test_name,
                )
                .order_by(DoctorNote.created_at.desc(), DoctorNote.id.desc())
            )
        )


class AccessLogRepository(BaseRepository[AccessLogEntry]):
    entity = AccessLogEntry
    default_order = (AccessLogEntry.created_at.desc(), AccessLogEntry.id.desc())

    def record(self, patient_id: int, actor: str, message: str) -> None:
        """Stage a log entry; it is committed with the surrounding unit of work."""
        self.db.add(AccessLogEntry(patient_id=patient_id, actor=actor, message=message[:300]))
