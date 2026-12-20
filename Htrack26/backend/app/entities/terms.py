"""A record of who agreed to which version of the terms, and when."""

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# Accounts that are asked to agree (admins are not).
TERMS_ROLES = ("patient", "doctor")


class TermsAcceptance(Base):
    """One row per account and terms version. ``account_id`` is the id in that role's table."""

    __tablename__ = "terms_acceptances"
    __table_args__ = (UniqueConstraint("role", "account_id", "version", name="uq_terms_acceptance"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(20))
    account_id: Mapped[int] = mapped_column(Integer, index=True)
    version: Mapped[str] = mapped_column(String(20))
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
