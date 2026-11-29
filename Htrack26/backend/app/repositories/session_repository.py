from sqlalchemy import delete, select

from app.entities import Patient, PatientSession
from app.repositories.base import BaseRepository


class SessionRepository(BaseRepository[PatientSession]):
    entity = PatientSession

    def get_with_active_patient(self, token_hash: str) -> tuple[PatientSession, Patient] | None:
        row = self.db.execute(
            select(PatientSession, Patient)
            .join(Patient, Patient.id == PatientSession.patient_id)
            .where(PatientSession.token_hash == token_hash, Patient.is_active.is_(True))
        ).first()
        return (row[0], row[1]) if row else None

    def delete_by_token_hash(self, token_hash: str) -> int:
        result = self.db.execute(delete(PatientSession).where(PatientSession.token_hash == token_hash))
        return result.rowcount

    def delete_for_patient(self, patient_id: int) -> None:
        self.db.execute(delete(PatientSession).where(PatientSession.patient_id == patient_id))
