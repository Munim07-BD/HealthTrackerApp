import uuid
from pathlib import Path

from sqlalchemy import delete

from app.core import file_crypto
from app.core.config import settings
from app.core.exceptions import (
    BadRequestError,
    InternalError,
    NotFoundError,
    PayloadTooLargeError,
    ensure_found,
)
from app.entities import DiagnosticResult, MedicalReport
from app.repositories.record_repositories import MedicalReportRepository
from app.services.record_service import PatientRecordService

# Allowed extension -> expected MIME type
FILE_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


def _has_valid_signature(extension: str, content: bytes) -> bool:
    """Check the file's magic bytes so a renamed file can't pass as another type."""
    if extension == ".pdf":
        return content.startswith(b"%PDF-")
    if extension in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff") and content.endswith(b"\xff\xd9")
    return content.startswith(b"\x89PNG\r\n\x1a\n")


def _clean_filename(filename: str | None) -> str:
    if not filename:
        raise BadRequestError("A filename is required.")
    name = filename.replace("\\", "/").split("/")[-1]
    if not name:
        raise BadRequestError("Invalid filename.")
    return name


class ReportService(PatientRecordService):
    repository_cls = MedicalReportRepository

    def upload(
        self, patient_id: int, filename: str | None, content_type: str | None, content: bytes
    ) -> MedicalReport:
        original_filename = _clean_filename(filename)
        extension = Path(original_filename).suffix.lower()

        file_type = FILE_TYPES.get(extension)
        if file_type is None:
            raise BadRequestError("Only PDF, JPG, JPEG and PNG are allowed.")
        if content_type != file_type:
            raise BadRequestError("File content type does not match extension.")
        if not content:
            raise BadRequestError("The uploaded file is empty.")
        if len(content) > settings.max_upload_bytes:
            raise PayloadTooLargeError(f"File size exceeds the {settings.max_upload_mb} MB limit.")
        if not _has_valid_signature(extension, content):
            raise BadRequestError("The file does not match its file type.")

        self.patients.require_active(patient_id)
        return self._store(patient_id, original_filename, extension, file_type, content)

    def get_owned(self, patient_id: int, report_id: int) -> MedicalReport:
        return ensure_found(
            self.records.get_for_patient(report_id, patient_id), "Medical report not found."
        )

    @staticmethod
    def file_path(report: MedicalReport) -> Path:
        upload_root = settings.upload_dir.resolve()
        path = (upload_root / report.stored_filename).resolve()
        if not path.is_relative_to(upload_root):
            raise BadRequestError("Invalid report file path.")
        if not path.is_file():
            raise NotFoundError("The report file is missing from storage.")
        return path

    def delete(self, patient_id: int, report_id: int) -> int:
        """Delete one of the patient's reports, its stored file and the values read from it.

        Returns how many saved values were removed with it.
        """
        report = self.get_owned(patient_id, report_id)
        removed = self.db.execute(
            delete(DiagnosticResult).where(
                DiagnosticResult.patient_id == patient_id,
                DiagnosticResult.report_id == report.id,
            )
        ).rowcount
        path = (settings.upload_dir / report.stored_filename).resolve()
        self.db.delete(report)
        self.db.commit()
        # The row is gone first, so a failed unlink never leaves a report without its file.
        if path.is_relative_to(settings.upload_dir.resolve()):
            path.unlink(missing_ok=True)
        return removed

    def stored_paths(self, patient_id: int) -> list[Path]:
        """Every stored report file of one patient (used when the account is deleted)."""
        upload_root = settings.upload_dir.resolve()
        paths = [(upload_root / report.stored_filename).resolve() for report in self.records.all_by_patient(patient_id)]
        return [path for path in paths if path.is_relative_to(upload_root)]

    def read_content(self, report: MedicalReport) -> bytes:
        """The report's original bytes, decrypted."""
        try:
            return file_crypto.read_file(self.file_path(report))
        except file_crypto.FileDecryptionError as error:
            raise InternalError(str(error)) from error

    def _store(
        self, patient_id: int, original_filename: str, extension: str, file_type: str, content: bytes
    ) -> MedicalReport:
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        stored_filename = f"{uuid.uuid4().hex}{extension}"
        path = settings.upload_dir / stored_filename
        try:
            file_crypto.write_new_file(path, content)  # encrypted at rest
            return self.records.save(
                MedicalReport(
                    patient_id=patient_id,
                    original_filename=original_filename,
                    stored_filename=stored_filename,
                    file_type=file_type,
                    file_size=len(content),
                    upload_status="uploaded",
                )
            )
        except Exception as error:
            # Never leave an orphaned file or a half-written row behind.
            path.unlink(missing_ok=True)
            self.db.rollback()
            raise InternalError("Medical report upload failed.") from error
