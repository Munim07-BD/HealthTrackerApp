"""Admin commands for doctor verification.

    python -m app.cli list-doctors
    python -m app.cli approve-doctor doctor@example.com
    python -m app.cli reject-doctor doctor@example.com

With Docker:  docker compose exec backend python -m app.cli approve-doctor doctor@example.com
"""

import argparse
import sys

from app.core.exceptions import AppError
from app.db.session import SessionLocal, init_db
from app.entities.doctor import VERIFICATION_APPROVED, VERIFICATION_REJECTED
from app.repositories.doctor_repository import DoctorRepository
from app.services.doctor_auth_service import DoctorAuthService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Htrack26 admin commands")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list-doctors", help="List every doctor account and its verification status")
    for name in ("approve-doctor", "reject-doctor"):
        command = commands.add_parser(name, help=f"{name.split('-')[0].title()} a doctor by email")
        command.add_argument("email")
    args = parser.parse_args(argv)

    init_db()
    with SessionLocal() as db:
        if args.command == "list-doctors":
            doctors = DoctorRepository(db).all()
            if not doctors:
                print("No doctor accounts yet.")
            for d in doctors:
                print(f"{d.id:>4}  {d.verification_status:<9} {d.email:<35} {d.full_name} ({d.specialty}, licence {d.licence_number})")
            return 0

        status = VERIFICATION_APPROVED if args.command == "approve-doctor" else VERIFICATION_REJECTED
        try:
            doctor = DoctorAuthService(db).set_verification(args.email, status)
        except AppError as error:
            print(error.message, file=sys.stderr)
            return 1
        print(f"{doctor.full_name} <{doctor.email}> is now {doctor.verification_status}.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
