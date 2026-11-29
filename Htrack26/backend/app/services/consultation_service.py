from app.core.exceptions import ConflictError, ensure_found
from app.entities import Consultation
from app.models.consultation import ConsultationCreate, ConsultationStatus
from app.repositories.record_repositories import ConsultationRepository
from app.services.record_service import PatientRecordService


class ConsultationService(PatientRecordService):
    repository_cls = ConsultationRepository

    def create(self, data: ConsultationCreate) -> Consultation:
        self.patients.require_active(data.patient_id)
        return self.records.save(Consultation(**data.model_dump()))

    def update_status(self, consultation_id: int, status: ConsultationStatus) -> Consultation:
        consultation = ensure_found(self.records.get(consultation_id), "Consultation not found.")
        if consultation.status == "completed" and status == "cancelled":
            raise ConflictError("A completed consultation cannot be cancelled.")
        consultation.status = status
        return self.records.save(consultation)
