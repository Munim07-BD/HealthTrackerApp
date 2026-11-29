from sqlalchemy import Select, or_, select

from app.entities import Patient
from app.repositories.base import BaseRepository, Page


class PatientRepository(BaseRepository[Patient]):
    entity = Patient

    def _active(self) -> Select:
        return select(Patient).where(Patient.is_active.is_(True)).order_by(Patient.id.desc())

    def get_active(self, patient_id: int) -> Patient | None:
        return self.db.scalar(self._active().where(Patient.id == patient_id))

    def get_by_code(self, patient_code: str) -> Patient | None:
        return self.db.scalar(select(Patient).where(Patient.patient_code == patient_code))

    def page_active(self, limit: int, offset: int) -> Page[Patient]:
        return self.paginate(self._active(), limit, offset)

    def search_active(self, term: str, limit: int, offset: int) -> Page[Patient]:
        escaped = term.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        pattern = f"%{escaped}%"
        matches = or_(
            *(
                column.ilike(pattern, escape="!")
                for column in (Patient.full_name, Patient.email, Patient.phone, Patient.patient_code)
            )
        )
        return self.paginate(self._active().where(matches), limit, offset)
