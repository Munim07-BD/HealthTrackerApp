from fastapi import APIRouter

from app.core.exceptions import ServiceUnavailableError
from app.db.session import ping_database

router = APIRouter(tags=["Health"])


@router.get("/health")
def health_check():
    return {"status": "healthy", "service": "Htrack26 API"}


@router.get("/database/health")
def database_health():
    if not ping_database():
        raise ServiceUnavailableError("Database connection failed.")
    return {
        "status": "connected",
        "database": "PostgreSQL",
        "message": "Htrack26 database is working",
    }
