from app.core.exceptions import ensure_found
from app.entities import Prescription
from app.models.prescription import PrescriptionCreate
from app.repositories.record_repositories import ConsultationRepository, PrescriptionRepository
from app.services.record_service import PatientRecordService


class PrescriptionService(PatientRecordService):
    repository_cls = PrescriptionRepository

    def create(self, data: PrescriptionCreate) -> Prescription:
        self.patients.require_active(data.patient_id)
        ensure_found(
            ConsultationRepository(self.db).get_for_patient(data.consultation_id, data.patient_id),
            "Consultation not found for this patient.",
        )
        return self.records.save(Prescription(**data.model_dump()))
