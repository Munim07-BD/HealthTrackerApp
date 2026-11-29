"""Engine, session factory and schema creation."""

from collections.abc import Iterator

from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.base import Base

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
    _shorten_patient_codes()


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
