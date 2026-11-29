import hashlib
import hmac
import re
import secrets
import sqlite3
import uuid

from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import (
    FastAPI, HTTPException, Query, UploadFile, File,
    status, Depends,
)
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator

from database import get_connection, init_db


# CONFIGURATION

UPLOAD_DIR = Path(__file__).resolve().parent / "uploads"
MAX_FILE_SIZE = 10 * 1024 * 1024
SESSION_DAYS = 7

ALLOWED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}

security = HTTPBearer(auto_error=False)


# SECURITY

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    password_hash = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=64,
    )
    return f"scrypt${salt.hex()}${password_hash.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, salt_hex, hash_hex = stored_hash.split("$")
        if algorithm != "scrypt":
            return False

        actual_hash = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=2**14,
            r=8,
            p=1,
            dklen=64,
        )
        return hmac.compare_digest(
            actual_hash,
            bytes.fromhex(hash_hex),
        )
    except (ValueError, TypeError):
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def utc_now():
    return datetime.now(timezone.utc)


def create_patient_session(patient_id: int):
    token = secrets.token_urlsafe(32)
    expires_at = utc_now() + timedelta(days=SESSION_DAYS)

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO patient_sessions
            (patient_id, token_hash, expires_at)
            VALUES (?, ?, ?)
            """,
            (patient_id, hash_token(token), expires_at.isoformat()),
        )

    return token, expires_at


def get_current_patient(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
):
    if credentials is None:
        raise HTTPException(401, "Please log in to continue.")

    with get_connection() as connection:
        session = connection.execute(
            """
            SELECT
                patient_sessions.patient_id,
                patient_sessions.expires_at,
                patients.patient_code,
                patients.full_name,
                patients.email,
                patients.phone,
                patients.date_of_birth
            FROM patient_sessions
            JOIN patients
                ON patients.id = patient_sessions.patient_id
            WHERE patient_sessions.token_hash = ?
            AND patients.is_active = 1
            """,
            (hash_token(credentials.credentials),),
        ).fetchone()

    if session is None:
        raise HTTPException(401, "Invalid login session.")

    try:
        expiry = datetime.fromisoformat(session["expires_at"])
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(401, "Invalid login session.")

    if expiry <= utc_now():
        raise HTTPException(401, "Session expired. Please log in again.")

    return dict(session)


def verify_patient_ownership(requested_patient_id: int, current_patient: dict):
    if requested_patient_id != current_patient["patient_id"]:
        raise HTTPException(
            403,
            "You are not allowed to access another patient's records.",
        )


# APPLICATION

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Htrack26 API",
    description="Backend API for the Htrack26 healthcare platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# REQUEST MODELS

class PatientCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=25)
    date_of_birth: date | None = None

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        if value is None:
            return None
        value = value.strip().lower()
        if not value:
            return None
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Please provide a valid email address.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        return value.strip() or None if value is not None else None


class PatientAccountCreate(PatientCreate):
    password: str = Field(min_length=8, max_length=128)


class PatientLogin(BaseModel):
    patient_code: str = Field(min_length=5, max_length=30)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("patient_code")
    @classmethod
    def normalize_patient_code(cls, value):
        return value.strip().upper()


class ConsultationCreate(BaseModel):
    patient_id: int = Field(gt=0)
    doctor_name: str = Field(min_length=2, max_length=120)
    consultation_date: date
    reason: str = Field(min_length=3, max_length=1000)
    status: Literal["scheduled", "completed", "cancelled"] = "scheduled"

    @field_validator("doctor_name", "reason")
    @classmethod
    def clean_text(cls, value):
        return value.strip()


class ConsultationStatusUpdate(BaseModel):
    status: Literal["scheduled", "completed", "cancelled"]


class PrescriptionCreate(BaseModel):
    patient_id: int = Field(gt=0)
    consultation_id: int = Field(gt=0)
    doctor_name: str = Field(min_length=2, max_length=120)
    prescription_details: str = Field(min_length=3, max_length=5000)
    prescribed_date: date

    @field_validator("doctor_name", "prescription_details")
    @classmethod
    def clean_text(cls, value):
        return value.strip()


# HELPERS

def patient_public_data(row):
    return {
        "id": row["id"],
        "patient_code": row["patient_code"],
        "full_name": row["full_name"],
        "email": row["email"],
        "phone": row["phone"],
        "date_of_birth": row["date_of_birth"],
        "created_at": row["created_at"],
    }


def insert_patient(patient, password_hash=None):
    try:
        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO patients
                (full_name, email, phone, date_of_birth, password_hash)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    patient.full_name,
                    patient.email,
                    patient.phone,
                    patient.date_of_birth.isoformat()
                    if patient.date_of_birth else None,
                    password_hash,
                ),
            )
            patient_id = cursor.lastrowid
            connection.execute(
                "UPDATE patients SET patient_code = ? WHERE id = ?",
                (f"HT26-{patient_id:06d}", patient_id),
            )
            row = connection.execute(
                "SELECT * FROM patients WHERE id = ?",
                (patient_id,),
            ).fetchone()

        return patient_public_data(row)

    except sqlite3.IntegrityError:
        raise HTTPException(409, "This email address is already registered.")


def require_active_patient(connection, patient_id):
    patient = connection.execute(
        "SELECT id FROM patients WHERE id = ? AND is_active = 1",
        (patient_id,),
    ).fetchone()

    if patient is None:
        raise HTTPException(404, "Active patient not found.")


# HEALTH

@app.get("/")
def home():
    return {
        "project": "Htrack26",
        "message": "Htrack26 backend is running",
        "status": "success",
    }


@app.get("/api/health")
def health_check():
    return {"status": "healthy", "service": "Htrack26 API"}


@app.get("/api/database/health")
def database_health():
    try:
        with get_connection() as connection:
            connection.execute("SELECT 1").fetchone()

        return {
            "status": "connected",
            "database": "SQLite",
            "message": "Htrack26 database is working",
        }
    except Exception:
        raise HTTPException(503, "Database connection failed.")


# AUTHENTICATION

@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register_patient_account(patient: PatientAccountCreate):
    saved = insert_patient(patient, hash_password(patient.password))
    return {
        "status": "success",
        "message": "Patient account created successfully.",
        "patient": saved,
    }


@app.post("/api/auth/login")
def patient_login(login: PatientLogin):
    with get_connection() as connection:
        patient = connection.execute(
            """
            SELECT id, patient_code, full_name, email, phone,
                   date_of_birth, password_hash, is_active
            FROM patients WHERE patient_code = ?
            """,
            (login.patient_code,),
        ).fetchone()

    if (
        patient is None
        or patient["password_hash"] is None
        or not patient["is_active"]
        or not verify_password(login.password, patient["password_hash"])
    ):
        raise HTTPException(401, "Invalid Patient ID or password.")

    token, expires_at = create_patient_session(patient["id"])

    return {
        "status": "success",
        "message": "Login successful.",
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat(),
        "patient": {
            key: patient[key]
            for key in (
                "id", "patient_code", "full_name",
                "email", "phone", "date_of_birth",
            )
        },
    }


@app.get("/api/auth/me")
def get_logged_in_patient(patient=Depends(get_current_patient)):
    return {"status": "success", "patient": patient}


@app.post("/api/auth/logout")
def patient_logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
):
    if credentials is None:
        raise HTTPException(401, "No active login session.")

    with get_connection() as connection:
        cursor = connection.execute(
            "DELETE FROM patient_sessions WHERE token_hash = ?",
            (hash_token(credentials.credentials),),
        )

    if cursor.rowcount == 0:
        raise HTTPException(401, "Invalid or expired session.")

    return {"status": "success", "message": "Logged out successfully."}


# PATIENTS

@app.post("/api/patients", status_code=status.HTTP_201_CREATED)
def register_patient(patient: PatientCreate):
    return {
        "status": "success",
        "message": "Patient registered successfully.",
        "patient": insert_patient(patient),
    }


@app.get("/api/patients")
def get_patients(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    with get_connection() as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM patients WHERE is_active = 1"
        ).fetchone()[0]

        rows = connection.execute(
            """
            SELECT id, patient_code, full_name, email, phone,
                   date_of_birth, created_at
            FROM patients WHERE is_active = 1
            ORDER BY id DESC LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()

    return {
        "status": "success",
        "total_patients": total,
        "limit": limit,
        "offset": offset,
        "patients": [dict(row) for row in rows],
    }


@app.get("/api/patients/search")
def search_patients(
    q: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    search_term = q.strip()
    if not search_term:
        raise HTTPException(400, "Please enter a search term.")

    escaped = (
        search_term.replace("!", "!!")
        .replace("%", "!%").replace("_", "!_")
    )
    pattern = f"%{escaped}%"

    condition = """
        is_active = 1 AND (
            full_name LIKE ? ESCAPE '!'
            OR email LIKE ? ESCAPE '!'
            OR phone LIKE ? ESCAPE '!'
            OR patient_code LIKE ? ESCAPE '!'
        )
    """

    with get_connection() as connection:
        total = connection.execute(
            f"SELECT COUNT(*) FROM patients WHERE {condition}",
            (pattern,) * 4,
        ).fetchone()[0]

        rows = connection.execute(
            f"""
            SELECT id, patient_code, full_name, email, phone,
                   date_of_birth, created_at
            FROM patients WHERE {condition}
            ORDER BY id DESC LIMIT ? OFFSET ?
            """,
            (pattern, pattern, pattern, pattern, limit, offset),
        ).fetchall()

    return {
        "status": "success",
        "search_query": search_term,
        "total_results": total,
        "limit": limit,
        "offset": offset,
        "patients": [dict(row) for row in rows],
    }


@app.get("/api/patients/{patient_id}")
def get_patient(
    patient_id: int,
    current_patient: dict = Depends(get_current_patient),
):
    verify_patient_ownership(patient_id, current_patient)

    with get_connection() as connection:
        patient = connection.execute(
            """
            SELECT id, patient_code, full_name, email, phone,
                   date_of_birth, created_at
            FROM patients WHERE id = ? AND is_active = 1
            """,
            (patient_id,),
        ).fetchone()

    if patient is None:
        raise HTTPException(404, "Patient not found.")

    return {"status": "success", "patient": dict(patient)}


@app.put("/api/patients/{patient_id}")
def update_patient(patient_id: int, patient: PatientCreate):
    try:
        with get_connection() as connection:
            require_active_patient(connection, patient_id)

            connection.execute(
                """
                UPDATE patients
                SET full_name = ?, email = ?, phone = ?, date_of_birth = ?
                WHERE id = ?
                """,
                (
                    patient.full_name,
                    patient.email,
                    patient.phone,
                    patient.date_of_birth.isoformat()
                    if patient.date_of_birth else None,
                    patient_id,
                ),
            )
            row = connection.execute(
                "SELECT * FROM patients WHERE id = ?",
                (patient_id,),
            ).fetchone()

        return {
            "status": "success",
            "message": "Patient updated successfully.",
            "patient": patient_public_data(row),
        }
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Another patient already uses this email.")


@app.delete("/api/patients/{patient_id}")
def delete_patient(patient_id: int):
    with get_connection() as connection:
        cursor = connection.execute(
            "UPDATE patients SET is_active = 0 WHERE id = ? AND is_active = 1",
            (patient_id,),
        )
        if cursor.rowcount == 0:
            raise HTTPException(404, "Active patient not found.")

        connection.execute(
            "DELETE FROM patient_sessions WHERE patient_id = ?",
            (patient_id,),
        )

    return {
        "status": "success",
        "message": "Patient deactivated successfully.",
        "patient_id": patient_id,
    }


# CONSULTATIONS

@app.post("/api/consultations", status_code=status.HTTP_201_CREATED)
def register_consultation(consultation: ConsultationCreate):
    with get_connection() as connection:
        require_active_patient(connection, consultation.patient_id)

        cursor = connection.execute(
            """
            INSERT INTO consultations
            (patient_id, doctor_name, consultation_date, reason, status)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                consultation.patient_id,
                consultation.doctor_name,
                consultation.consultation_date.isoformat(),
                consultation.reason,
                consultation.status,
            ),
        )
        saved = connection.execute(
            "SELECT * FROM consultations WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()

    return {
        "status": "success",
        "message": "Consultation registered successfully.",
        "consultation": dict(saved),
    }


@app.get("/api/patients/{patient_id}/consultations")
def get_patient_consultations(
    patient_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_patient: dict = Depends(get_current_patient),
):
    verify_patient_ownership(patient_id, current_patient)

    with get_connection() as connection:
        require_active_patient(connection, patient_id)

        total = connection.execute(
            "SELECT COUNT(*) FROM consultations WHERE patient_id = ?",
            (patient_id,),
        ).fetchone()[0]

        rows = connection.execute(
            """
            SELECT id, patient_id, doctor_name, consultation_date,
                   reason, status, created_at
            FROM consultations WHERE patient_id = ?
            ORDER BY consultation_date DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (patient_id, limit, offset),
        ).fetchall()

    return {
        "status": "success",
        "patient_id": patient_id,
        "total_consultations": total,
        "limit": limit,
        "offset": offset,
        "consultations": [dict(row) for row in rows],
    }


@app.put("/api/consultations/{consultation_id}")
def update_consultation_status(
    consultation_id: int,
    update: ConsultationStatusUpdate,
):
    with get_connection() as connection:
        existing = connection.execute(
            "SELECT id, status FROM consultations WHERE id = ?",
            (consultation_id,),
        ).fetchone()

        if existing is None:
            raise HTTPException(404, "Consultation not found.")

        if existing["status"] == "completed" and update.status == "cancelled":
            raise HTTPException(409, "A completed consultation cannot be cancelled.")

        connection.execute(
            "UPDATE consultations SET status = ? WHERE id = ?",
            (update.status, consultation_id),
        )
        updated = connection.execute(
            "SELECT * FROM consultations WHERE id = ?",
            (consultation_id,),
        ).fetchone()

    return {
        "status": "success",
        "message": "Consultation status updated successfully.",
        "consultation": dict(updated),
    }


# PRESCRIPTIONS

@app.post("/api/prescriptions", status_code=status.HTTP_201_CREATED)
def register_prescription(prescription: PrescriptionCreate):
    with get_connection() as connection:
        require_active_patient(connection, prescription.patient_id)

        consultation = connection.execute(
            """
            SELECT id FROM consultations
            WHERE id = ? AND patient_id = ?
            """,
            (prescription.consultation_id, prescription.patient_id),
        ).fetchone()

        if consultation is None:
            raise HTTPException(404, "Consultation not found for this patient.")

        cursor = connection.execute(
            """
            INSERT INTO prescriptions
            (patient_id, consultation_id, doctor_name,
             prescription_details, prescribed_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                prescription.patient_id,
                prescription.consultation_id,
                prescription.doctor_name,
                prescription.prescription_details,
                prescription.prescribed_date.isoformat(),
            ),
        )
        saved = connection.execute(
            "SELECT * FROM prescriptions WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()

    return {
        "status": "success",
        "message": "Prescription registered successfully.",
        "prescription": dict(saved),
    }


@app.get("/api/patients/{patient_id}/prescriptions")
def get_patient_prescriptions(
    patient_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_patient: dict = Depends(get_current_patient),
):
    verify_patient_ownership(patient_id, current_patient)

    with get_connection() as connection:
        require_active_patient(connection, patient_id)

        total = connection.execute(
            "SELECT COUNT(*) FROM prescriptions WHERE patient_id = ?",
            (patient_id,),
        ).fetchone()[0]

        rows = connection.execute(
            """
            SELECT id, patient_id, consultation_id, doctor_name,
                   prescription_details, prescribed_date, created_at
            FROM prescriptions WHERE patient_id = ?
            ORDER BY prescribed_date DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            (patient_id, limit, offset),
        ).fetchall()

    return {
        "status": "success",
        "patient_id": patient_id,
        "total_prescriptions": total,
        "limit": limit,
        "offset": offset,
        "prescriptions": [dict(row) for row in rows],
    }


# MEDICAL REPORTS

@app.post("/api/patients/{patient_id}/reports")
async def upload_medical_report(
    patient_id: int,
    file: UploadFile = File(...),
    current_patient: dict = Depends(get_current_patient),
):
    stored_path = None

    try:
        verify_patient_ownership(patient_id, current_patient)

        if not file.filename:
            raise HTTPException(400, "A filename is required.")

        original_filename = file.filename.replace("\\", "/").split("/")[-1]
        if not original_filename:
            raise HTTPException(400, "Invalid filename.")

        extension = Path(original_filename).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            raise HTTPException(400, "Only PDF, JPG, JPEG and PNG are allowed.")

        expected_type = ALLOWED_EXTENSIONS[extension]
        if file.content_type != expected_type:
            raise HTTPException(400, "File content type does not match extension.")

        content = await file.read(MAX_FILE_SIZE + 1)

        if not content:
            raise HTTPException(400, "The uploaded file is empty.")
        if len(content) > MAX_FILE_SIZE:
            raise HTTPException(413, "File size exceeds the 10 MB limit.")

        if extension == ".pdf":
            valid_signature = content.startswith(b"%PDF-")
        elif extension in {".jpg", ".jpeg"}:
            valid_signature = (
                content.startswith(b"\xff\xd8\xff")
                and content.endswith(b"\xff\xd9")
            )
        else:
            valid_signature = content.startswith(b"\x89PNG\r\n\x1a\n")

        if not valid_signature:
            raise HTTPException(400, "The file does not match its file type.")

        with get_connection() as connection:
            require_active_patient(connection, patient_id)

        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        stored_filename = f"{uuid.uuid4().hex}{extension}"
        stored_path = UPLOAD_DIR / stored_filename

        with stored_path.open("xb") as destination:
            destination.write(content)

        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO medical_reports
                (patient_id, original_filename, stored_filename,
                 file_type, file_size, upload_status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_id, original_filename, stored_filename,
                    expected_type, len(content), "uploaded",
                ),
            )
            report_id = cursor.lastrowid

        return {
            "status": "success",
            "message": "Medical report uploaded successfully.",
            "report": {
                "id": report_id,
                "patient_id": patient_id,
                "original_filename": original_filename,
                "file_type": expected_type,
                "file_size": len(content),
                "upload_status": "uploaded",
            },
        }

    except HTTPException:
        if stored_path is not None:
            stored_path.unlink(missing_ok=True)
        raise
    except Exception:
        if stored_path is not None:
            stored_path.unlink(missing_ok=True)
        raise HTTPException(500, "Medical report upload failed.")
    finally:
        await file.close()


@app.get("/api/patients/{patient_id}/reports")
def get_patient_reports(
    patient_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_patient: dict = Depends(get_current_patient),
):
    verify_patient_ownership(patient_id, current_patient)

    with get_connection() as connection:
        require_active_patient(connection, patient_id)

        total = connection.execute(
            "SELECT COUNT(*) FROM medical_reports WHERE patient_id = ?",
            (patient_id,),
        ).fetchone()[0]

        rows = connection.execute(
            """
            SELECT id, patient_id, original_filename, file_type,
                   file_size, upload_status, created_at
            FROM medical_reports WHERE patient_id = ?
            ORDER BY id DESC LIMIT ? OFFSET ?
            """,
            (patient_id, limit, offset),
        ).fetchall()

    return {
        "status": "success",
        "patient_id": patient_id,
        "total_reports": total,
        "limit": limit,
        "offset": offset,
        "reports": [dict(row) for row in rows],
    }


# VIEW OR DOWNLOAD ONE MEDICAL REPORT

@app.get("/api/patients/{patient_id}/reports/{report_id}/view")
def view_patient_report(
    patient_id: int,
    report_id: int,
    current_patient: dict = Depends(get_current_patient),
):
    verify_patient_ownership(patient_id, current_patient)

    with get_connection() as connection:
        report = connection.execute(
            """
            SELECT id, patient_id, original_filename,
                   stored_filename, file_type
            FROM medical_reports
            WHERE id = ? AND patient_id = ?
            """,
            (report_id, patient_id),
        ).fetchone()

    if report is None:
        raise HTTPException(404, "Medical report not found.")

    upload_root = UPLOAD_DIR.resolve()
    report_path = (upload_root / report["stored_filename"]).resolve()

    if not report_path.is_relative_to(upload_root):
        raise HTTPException(400, "Invalid report file path.")

    if not report_path.is_file():
        raise HTTPException(404, "The report file is missing from storage.")

    return FileResponse(
        path=report_path,
        media_type=report["file_type"],
        filename=report["original_filename"],
        content_disposition_type="inline",
    )

@app.put("/api/auth/profile")
def update_own_profile(patient: PatientCreate, current_patient: dict = Depends(get_current_patient)):
    return update_patient(current_patient["patient_id"], patient)

@app.get("/api/auth/history")
def patient_history(current_patient: dict = Depends(get_current_patient)):
    pid = current_patient["patient_id"]
    with get_connection() as connection:
        events = []
        for table, kind, title, day in [
            ("medical_reports", "Report", "original_filename", "created_at"),
            ("consultations", "Consultation", "doctor_name", "consultation_date"),
            ("prescriptions", "Prescription", "doctor_name", "prescribed_date"),
        ]:
            rows = connection.execute(f"SELECT id, {title} AS title, {day} AS date FROM {table} WHERE patient_id = ?", (pid,)).fetchall()
            events.extend({**dict(row), "kind": kind} for row in rows)
    events.sort(key=lambda event: event["date"] or "", reverse=True)
    return {"events": events}

@app.get("/api/auth/results")
def diagnostic_results(current_patient: dict = Depends(get_current_patient)):
    with get_connection() as connection:
        rows = connection.execute("SELECT * FROM diagnostic_results WHERE patient_id = ? ORDER BY test_date, id", (current_patient["patient_id"],)).fetchall()
    return {"results": [dict(row) for row in rows]}

class DiagnosticResult(BaseModel):
    test_name: str = Field(min_length=1, max_length=100)
    value: float = Field(allow_inf_nan=False)
    unit: str = Field(min_length=1, max_length=40)
    test_date: date
    report_id: int | None = None

@app.post("/api/auth/results")
def save_diagnostic_result(result: DiagnosticResult, current_patient: dict = Depends(get_current_patient)):
    pid = current_patient["patient_id"]
    with get_connection() as connection:
        if result.report_id is not None and not connection.execute("SELECT id FROM medical_reports WHERE id=? AND patient_id=?", (result.report_id, pid)).fetchone():
            raise HTTPException(404, "Report not found")
        cursor = connection.execute("INSERT INTO diagnostic_results(patient_id, report_id, test_name, value, unit, test_date) VALUES (?,?,?,?,?,?)", (pid, result.report_id, result.test_name.strip(), result.value, result.unit.strip(), result.test_date.isoformat()))
    return {"id": cursor.lastrowid}

@app.get("/api/auth/reports/{report_id}/extract")
def extract_report(report_id: int, current_patient: dict = Depends(get_current_patient)):
    from report_extraction import extract_candidates
    with get_connection() as connection:
        report = connection.execute("SELECT * FROM medical_reports WHERE id=? AND patient_id=?", (report_id, current_patient["patient_id"])).fetchone()
    if report is None:
        raise HTTPException(404, "Report not found")
    if report["file_type"] != "application/pdf":
        raise HTTPException(400, "Only text-based PDF extraction is supported.")
    path = (UPLOAD_DIR / report["stored_filename"]).resolve()
    if not path.is_relative_to(UPLOAD_DIR.resolve()) or not path.is_file():
        raise HTTPException(404, "Report file not found")
    try:
        return {"candidates": extract_candidates(path)}
    except ImportError:
        raise HTTPException(503, "Install pdfplumber in the backend environment.")
    except Exception:
        raise HTTPException(422, "Unable to extract PDF text.")
