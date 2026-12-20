"""Self-service account requests: agreeing to the terms and deleting an account."""

from typing import Literal

from pydantic import BaseModel, Field


class TermsAccept(BaseModel):
    version: str = Field(min_length=1, max_length=20)


class AccountDeletion(BaseModel):
    # Kept exactly as typed: it is checked against the stored password.
    password: str = Field(min_length=1, max_length=128)
    # The person must type DELETE, so the account is never deleted by accident.
    confirm: Literal["DELETE"]
