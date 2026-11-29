import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATABASE_PATH = DATA_DIR / "htrack26.db"


def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )

    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def init_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    with get_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE,
                phone TEXT,
                date_of_birth TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS medical_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL,
                file_type TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                upload_status TEXT NOT NULL DEFAULT 'uploaded',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id)
                    REFERENCES patients(id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS consultations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_name TEXT,
                consultation_date TEXT,
                reason TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id)
                    REFERENCES patients(id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS prescriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                consultation_id INTEGER,
                doctor_name TEXT,
                prescription_details TEXT NOT NULL,
                prescribed_date TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id)
                    REFERENCES patients(id)
                    ON DELETE CASCADE,
                FOREIGN KEY (consultation_id)
                    REFERENCES consultations(id)
                    ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS diagnostic_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL REFERENCES patients(id),
                report_id INTEGER REFERENCES medical_reports(id),
                test_name TEXT NOT NULL,
                value REAL NOT NULL,
                unit TEXT NOT NULL,
                test_date TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_reports_patient
                ON medical_reports(patient_id);

            CREATE INDEX IF NOT EXISTS idx_consultations_patient
                ON consultations(patient_id);

            CREATE INDEX IF NOT EXISTS idx_prescriptions_patient
                ON prescriptions(patient_id);
            """
        )

        # Read existing patient table columns.
        patient_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(patients)"
            ).fetchall()
        }

        # Preserve existing patient records.
        if "is_active" not in patient_columns:
            connection.execute(
                """
                ALTER TABLE patients
                ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1
                """
            )

        if "patient_code" not in patient_columns:
            connection.execute(
                """
                ALTER TABLE patients
                ADD COLUMN patient_code TEXT
                """
            )

        if "password_hash" not in patient_columns:
            connection.execute(
                """
                ALTER TABLE patients
                ADD COLUMN password_hash TEXT
                """
            )

        # Assign Patient IDs to existing records.
        connection.execute(
            """
            UPDATE patients
            SET patient_code = 'HT26-' || printf('%06d', id)
            WHERE patient_code IS NULL
            """
        )

        # Make Patient IDs unique.
        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS
            idx_patients_patient_code
            ON patients(patient_code)
            """
        )

        # Store hashed login sessions, never raw tokens.
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS patient_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id)
                    REFERENCES patients(id)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_patient
                ON patient_sessions(patient_id);

            CREATE INDEX IF NOT EXISTS idx_sessions_expiry
                ON patient_sessions(expires_at);
            """
        )


if __name__ == "__main__":
    init_db()

    print("Htrack26 SQLite database initialized successfully.")
    print(f"Database location: {DATABASE_PATH}")