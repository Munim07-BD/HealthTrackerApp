"""Self-service account actions shared by patients and doctors.

- Agreeing to the current version of the terms.
- Changing one's own password (other devices are logged out).
- Patients only: permanently deleting their account and everything in it.
- For admins: permanently deleting a patient or a doctor account.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.exceptions import BadRequestError, NotFoundError
from app.core.security import hash_password, hash_token, verify_password
from app.db.base import Base
from app.entities import AccessGrant, AccessLogEntry, Doctor, DoctorSession, Patient, PatientSession
from app.entities.terms import TERMS_ROLES, TermsAcceptance
from app.models.admin import PasswordChange
from app.services.report_service import ReportService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _Role:
    account: type
    session: type
    session_owner: object  # the session column holding the account id


_ROLES = {
    "patient": _Role(Patient, PatientSession, PatientSession.patient_id),
    "doctor": _Role(Doctor, DoctorSession, DoctorSession.doctor_id),
}


class AccountService:
    def __init__(self, db: Session):
        self.db = db

    def _account(self, role: str, account_id: int):
        account = self.db.get(_ROLES[role].account, account_id)
        if account is None:
            raise NotFoundError("Account not found.")
        return account

    # --- terms --------------------------------------------------------------------

    def terms_status(self, role: str, account_id: int) -> dict:
        assert role in TERMS_ROLES
        accepted_at = self.db.scalar(
            select(TermsAcceptance.accepted_at).where(
                TermsAcceptance.role == role,
                TermsAcceptance.account_id == account_id,
                TermsAcceptance.version == settings.terms_version,
            )
        )
        return {
            "version": settings.terms_version,
            "accepted": accepted_at is not None,
            "accepted_at": accepted_at.isoformat() if accepted_at else None,
        }

    def accept_terms(self, role: str, account_id: int, version: str) -> dict:
        if version.strip() != settings.terms_version:
            raise BadRequestError("These terms have changed. Please reload the app and read them again.")
        if not self.terms_status(role, account_id)["accepted"]:
            self.db.add(TermsAcceptance(role=role, account_id=account_id, version=settings.terms_version))
            try:
                self.db.commit()
            except IntegrityError:  # accepted twice at the same moment
                self.db.rollback()
        return self.terms_status(role, account_id)

    # --- password -----------------------------------------------------------------

    def change_password(self, role: str, account_id: int, token: str, data: PasswordChange) -> None:
        account = self._account(role, account_id)
        if not (account.password_hash and verify_password(data.current_password, account.password_hash)):
            raise BadRequestError("Your current password is not correct.")
        if data.current_password == data.new_password:
            raise BadRequestError("Choose a new password that is different from the current one.")
        account.password_hash = hash_password(data.new_password)
        spec = _ROLES[role]
        # Log out every other device, keep this one.
        self.db.execute(
            delete(spec.session).where(
                spec.session_owner == account_id,
                spec.session.token_hash != hash_token(token),
            )
        )
        self.db.commit()

    # --- deleting a patient account -----------------------------------------------

    def delete_patient(self, patient_id: int, password: str) -> int:
        """Permanently delete a patient, their files and all their data.

        Returns how many stored report files were removed.
        """
        patient = self._account("patient", patient_id)
        if not (patient.password_hash and verify_password(password, patient.password_hash)):
            raise BadRequestError("Your password is not correct.")
        return self.erase_patient(patient_id)

    def _delete_rows_owned_by(self, owner_table: str, owner_id: int) -> None:
        """Every row pointing at one account, children before parents.

        The database would cascade most of this, but deleting it explicitly does
        not depend on how the database enforces foreign keys.
        """
        for table in reversed(Base.metadata.sorted_tables):
            if table.name == owner_table:
                continue
            for column in table.columns:
                if any(fk.column.table.name == owner_table for fk in column.foreign_keys):
                    self.db.execute(table.delete().where(column == owner_id))

    def erase_patient(self, patient_id: int) -> int:
        """Delete a patient, their files and all their data, without asking for a password.

        Used by the patient (after the password check above) and by admins.
        Returns how many stored report files were removed.
        """
        patient = self._account("patient", patient_id)
        files: list[Path] = ReportService(self.db).stored_paths(patient_id)

        self._delete_rows_owned_by(Patient.__tablename__, patient_id)
        self.db.execute(
            delete(TermsAcceptance).where(
                TermsAcceptance.role == "patient", TermsAcceptance.account_id == patient_id
            )
        )
        self.db.delete(patient)
        # Admins can see that the account went, but nothing that was in it.
        self.db.commit()

        removed = 0
        for path in files:
            try:
                path.unlink(missing_ok=True)
                removed += 1
            except OSError:
                logger.warning("Could not delete report file %s of a deleted patient.", path.name)
        return removed


    # --- deleting a doctor account (admins only) ----------------------------------

    def erase_doctor(self, doctor_id: int, doctor_name: str) -> int:
        """Delete a doctor with their sessions, notes, notifications, access hours and
        every sharing grant to them, including colleague and referral grants that hang
        off theirs. Patients' own records stay.

        Each patient who had shared with the doctor gets a line in their access log.
        Returns how many patients that was.
        """
        doctor = self._account("doctor", doctor_id)
        grants = self.db.scalars(
            select(AccessGrant).where(
                (AccessGrant.doctor_id == doctor_id) | (AccessGrant.added_by_doctor_id == doctor_id)
            )
        ).all()
        patients = {grant.patient_id for grant in grants if grant.doctor_id == doctor_id}
        # Colleague and referral grants are only valid through their parent: they go too.
        ids = {grant.id for grant in grants}
        frontier = set(ids)
        while frontier:
            children = set(self.db.scalars(
                select(AccessGrant.id).where(AccessGrant.parent_grant_id.in_(frontier))
            ).all()) - ids
            ids |= children
            frontier = children
        if ids:
            # Deepest first, so no grant is removed before the grants that point to it.
            remaining = set(ids)
            while remaining:
                parents = set(self.db.scalars(
                    select(AccessGrant.parent_grant_id).where(AccessGrant.id.in_(remaining))
                ).all())
                leaves = remaining - parents
                self.db.execute(delete(AccessGrant).where(AccessGrant.id.in_(leaves)))
                remaining -= leaves
        self._delete_rows_owned_by(Doctor.__tablename__, doctor_id)
        self.db.execute(
            delete(TermsAcceptance).where(
                TermsAcceptance.role == "doctor", TermsAcceptance.account_id == doctor_id
            )
        )
        for patient_id in sorted(patients):
            self.db.add(AccessLogEntry(
                patient_id=patient_id,
                actor="system",
                message=f"{doctor_name}'s account was deleted by an admin. Their access to your data has ended.",
            ))
        self.db.delete(doctor)
        self.db.commit()
        return len(patients)
