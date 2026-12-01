"""Application settings, loaded from environment variables and backend/.env."""

from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

# backend/ directory (this file lives in backend/app/core/)
BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Htrack26 API"
    app_description: str = "Backend API for the Htrack26 healthcare platform"
    app_version: str = "1.0.0"

    # PostgreSQL (same variable names the postgres Docker image uses)
    postgres_user: str = "htrack26"
    postgres_password: str = ""
    postgres_db: str = "htrack26"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_sslmode: str = "require"

    # Full SQLAlchemy URL override (e.g. sqlite for tests). Wins over POSTGRES_*.
    database_url: str | None = None

    upload_dir: Path = BASE_DIR / "uploads"
    max_upload_mb: int = 10
    session_days: int = 7
    cors_origins: str = "*"  # comma-separated list, or *

    # First admin account. Created on start-up when no admin with this email
    # exists yet; an existing admin's password is never overwritten from here.
    admin_email: str | None = None
    admin_password: str | None = None
    admin_name: str = "Htrack26 Admin"

    # Time zone suggested for doctors' prescription access hours (IANA name).
    default_timezone: str = "Asia/Dhaka"

    @model_validator(mode="after")
    def require_db_password(self):
        if not self.database_url and not self.postgres_password:
            raise ValueError("POSTGRES_PASSWORD must be set (see backend/.env.example).")
        return self

    @property
    def sqlalchemy_url(self) -> URL | str:
        if self.database_url:
            return self.database_url
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password,
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
            query={"sslmode": self.postgres_sslmode},
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


settings = Settings()
