"""Admin commands. Most of this is also in the admin portal; these work without it.

    python -m app.cli create-admin admin@example.com --name "Site Admin"
    python -m app.cli list-admins
    python -m app.cli set-admin-password admin@example.com
    python -m app.cli list-doctors
    python -m app.cli approve-doctor doctor@example.com
    python -m app.cli reject-doctor doctor@example.com --note "Licence number not found"

Passwords are asked for interactively unless --password is given.
With Docker:  docker compose exec backend python -m app.cli create-admin admin@example.com
"""

import argparse
import getpass
import sys

from pydantic import ValidationError

from app.core.exceptions import AppError
from app.db.session import SessionLocal, init_db
from app.entities.doctor import VERIFICATION_APPROVED, VERIFICATION_REJECTED
from app.models.admin import AdminCreate
from app.repositories.admin_repository import AdminRepository
from app.repositories.doctor_repository import DoctorRepository
from app.services.admin_auth_service import AdminAuthService
from app.services.doctor_auth_service import DoctorAuthService


def _password(given: str | None) -> str:
    if given:
        return given
    first = getpass.getpass("Password (at least 8 characters): ")
    if first != getpass.getpass("Repeat password: "):
        raise AppError("Passwords do not match.")
    return first


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Htrack26 admin commands")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-admin", help="Create an admin account for the admin portal")
    create.add_argument("email")
    create.add_argument("--name", default="Htrack26 Admin")
    create.add_argument("--password", help="Asked for interactively when left out")

    commands.add_parser("list-admins", help="List admin accounts")

    reset = commands.add_parser("set-admin-password", help="Reset an admin's password and reactivate them")
    reset.add_argument("email")
    reset.add_argument("--password", help="Asked for interactively when left out")

    commands.add_parser("list-doctors", help="List every doctor account and its verification status")
    for name in ("approve-doctor", "reject-doctor"):
        command = commands.add_parser(name, help=f"{name.split('-')[0].title()} a doctor by email")
        command.add_argument("email")
        command.add_argument("--note", help="Shown to the doctor (e.g. the reason for a rejection)")
    args = parser.parse_args(argv)

    init_db()
    with SessionLocal() as db:
        try:
            if args.command == "create-admin":
                data = AdminCreate(full_name=args.name, email=args.email, password=_password(args.password))
                admin = AdminAuthService(db).create(data)
                print(f"Admin {admin.full_name} <{admin.email}> created. Log in with the Admin option in the app.")
                return 0

            if args.command == "list-admins":
                admins = AdminRepository(db).all()
                if not admins:
                    print("No admin accounts yet. Create one with: python -m app.cli create-admin EMAIL")
                for a in admins:
                    print(f"{a.id:>4}  {'active' if a.is_active else 'inactive':<9} {a.email:<35} {a.full_name}")
                return 0

            if args.command == "set-admin-password":
                admin = AdminAuthService(db).set_password(args.email, _password(args.password))
                print(f"Password for {admin.email} updated. They have been logged out everywhere.")
                return 0

            if args.command == "list-doctors":
                doctors = DoctorRepository(db).all()
                if not doctors:
                    print("No doctor accounts yet.")
                for d in doctors:
                    state = d.verification_status if d.is_active else "suspended"
                    print(f"{d.id:>4}  {state:<9} {d.email:<35} {d.full_name} ({d.specialty}, licence {d.licence_number})")
                return 0

            status = VERIFICATION_APPROVED if args.command == "approve-doctor" else VERIFICATION_REJECTED
            doctor = DoctorAuthService(db).set_verification(args.email, status, args.note)
            print(f"{doctor.full_name} <{doctor.email}> is now {doctor.verification_status}.")
            return 0
        except AppError as error:
            print(error.message, file=sys.stderr)
            return 1
        except ValidationError as error:
            for problem in error.errors():
                print(f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main())
