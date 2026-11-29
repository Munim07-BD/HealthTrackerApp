from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, patient_fk


class MedicalReport(TimestampMixin, Base):
    __tablename__ = "medical_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = patient_fk()
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(64), unique=True)
    file_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int]
    upload_status: Mapped[str] = mapped_column(String(20), default="uploaded")

    @property
    def is_pdf(self) -> bool:
        return self.file_type == "application/pdf"
