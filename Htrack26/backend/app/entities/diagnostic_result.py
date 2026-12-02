from datetime import date

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, patient_fk


class DiagnosticResult(Base):
    __tablename__ = "diagnostic_results"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = patient_fk()
    report_id: Mapped[int | None] = mapped_column(
        ForeignKey("medical_reports.id", ondelete="SET NULL")
    )
    test_name: Mapped[str] = mapped_column(String(100))
    value: Mapped[float]
    unit: Mapped[str] = mapped_column(String(40))
    test_date: Mapped[date]
    reference_low: Mapped[float | None]
    reference_high: Mapped[float | None]
