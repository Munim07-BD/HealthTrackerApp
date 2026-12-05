"""Engine, session factory and schema creation."""

import logging
from collections.abc import Iterator

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.base import Base

logger = logging.getLogger(__name__)

_is_sqlite = make_url(settings.sqlalchemy_url).get_backend_name() == "sqlite"

engine = create_engine(
    settings.sqlalchemy_url,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ping_database() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False


def init_db() -> None:
    import app.entities  # noqa: F401  (registers every entity on Base.metadata)

    Base.metadata.create_all(bind=engine)
    _add_missing_columns()
    _shorten_patient_codes()
    _create_first_admin()


def _add_missing_columns() -> None:
    """Add new nullable columns to tables that already existed.

    ``create_all`` creates missing tables but never alters existing ones, so a
    database made by an older version would lack columns added since (such as
    doctors.verification_note). Only nullable columns without defaults are
    added; anything else needs a real migration and is reported instead.
    """
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue
                if not column.nullable or column.server_default is not None:
                    logger.warning("Column %s.%s is missing and must be added by hand.", table.name, column.name)
                    continue
                column_type = column.type.compile(dialect=engine.dialect)
                preparer = engine.dialect.identifier_preparer
                connection.execute(
                    text(
                        f"ALTER TABLE {preparer.quote(table.name)} "
                        f"ADD COLUMN {preparer.quote(column.name)} {column_type}"
                    )
                )


def _create_first_admin() -> None:
    """Create the admin from ADMIN_EMAIL / ADMIN_PASSWORD if it doesn't exist yet."""
    if not (settings.admin_email and settings.admin_password):
        return
    from app.services.admin_auth_service import AdminAuthService

    with SessionLocal() as db:
        AdminAuthService(db).ensure_admin(settings.admin_email, settings.admin_password, settings.admin_name)


def _shorten_patient_codes() -> None:
    """Rewrite old long Patient IDs (HT26-000001) to the short form (HT26-01).

    Safe to run on every start: rows already in the short form are left alone.
    """
    from app.entities.patient import Patient, format_patient_code

    with SessionLocal() as db:
        changed = False
        for patient in db.scalars(select(Patient).where(Patient.patient_code.is_not(None))):
            short = format_patient_code(patient.id)
            if patient.patient_code != short:
                patient.patient_code = short
                changed = True
        if changed:
            db.commit()
