# Htrack26 Backend (FastAPI + SQLAlchemy + PostgreSQL)

REST API for the Htrack26 health tracker.

## Architecture

The code is split into layers. A request flows top to bottom, and each layer only
talks to the one below it:

```
HTTP request
   │
   ▼
controllers/   Controller – FastAPI routes. Parse input, call a service, return a view. No logic.
   │
   ▼
services/      Business rules (validation beyond types, ownership, workflows). HTTP-agnostic.
   │
   ▼
repositories/  Data access. All SQLAlchemy queries live here.
   │
   ▼
entities/      Entity – SQLAlchemy ORM classes = database tables.

models/        Model – Pydantic request DTOs (input validation).
views/         View  – Pydantic response shapes + JSON envelope helpers (output).
```

```
backend/
├── app/
│   ├── main.py                  # App factory: CORS, error handler, routers, startup
│   ├── core/
│   │   ├── config.py            # Settings from env / .env (pydantic-settings)
│   │   ├── security.py          # Password hashing, token helpers
│   │   └── exceptions.py        # Domain errors -> HTTP status codes
│   ├── db/
│   │   ├── base.py              # DeclarativeBase, TimestampMixin, patient_fk()
│   │   └── session.py           # Engine, session-per-request, create tables
│   ├── entities/                # Patient, PatientSession, Consultation, Prescription,
│   │                            # MedicalReport, DiagnosticResult
│   ├── models/                  # Request bodies (PatientCreate, ConsultationCreate, ...)
│   ├── repositories/
│   │   ├── base.py              # Generic CRUD + pagination (written once)
│   │   ├── patient_repository.py
│   │   ├── session_repository.py
│   │   └── record_repositories.py
│   ├── services/                # auth, patient, consultation, prescription, report, diagnostic
│   ├── views/                   # Response shapes + success()/paginated() helpers
│   └── controllers/             # One router per resource + deps.py + router.py
├── tests/                       # Run on SQLite – no Postgres needed
├── uploads/                     # Uploaded medical reports (git-ignored)
├── Dockerfile
├── requirements.txt / requirements-dev.txt
├── .env.example                 # Template – copy to .env
└── .env                         # Your real settings (git-ignored)
```

### Principles applied
- **DRY**: pagination, patient-scoped queries, "get or 404", the response envelope and
  auth/ownership checks are each written once (`BaseRepository`, `PatientRecordService`,
  `ensure_found`, `views/response.py`, `controllers/deps.py`).
- **KISS**: synchronous SQLAlchemy, plain classes, no extra frameworks; tables are
  created automatically on startup.
- **Clean code**: services raise domain errors (`NotFoundError`, `ConflictError`, ...) and never
  touch HTTP. One handler in `main.py` turns them into `{"detail": "..."}` responses.

## Configuration (`.env`)

```bash
cp .env.example .env     # then set a strong POSTGRES_PASSWORD
```

All settings are read from `backend/.env` (or real environment variables, which take
precedence). See `.env.example` for every option.

## Run with Docker (recommended)

From the project root:

```bash
docker compose up -d --build
```

This starts:
- **db**: PostgreSQL 17. Data lives in the `pgdata` Docker volume.
- **backend**: the API on http://localhost:8000 (docs at `/docs`).

### Database connection security
- Credentials come only from `.env`; nothing is hard-coded.
- On first start, `docker/postgres/init-ssl.sh` generates a **unique TLS certificate** for the
  database, turns SSL on (TLS 1.2+), and changes `pg_hba.conf` to `hostssl … scram-sha-256`.
  **Unencrypted or password-less TCP connections are rejected.**
- The API connects with `sslmode=require` (`POSTGRES_SSLMODE`).
- Postgres is published on `127.0.0.1:5432` only, so it isn't reachable from your network.

Useful commands:

```bash
docker compose logs -f backend        # API logs
docker compose exec db psql -U htrack26 -d htrack26   # SQL shell
docker compose down                   # stop (data kept)
docker compose down -v                # stop and DELETE the database volume
```

## Admin portal

Select **Admin → Register** in the app to create the first admin account. Once an
admin exists, create additional accounts from **Admin Accounts** in the portal.

You can also create an admin from the project directory. The command prompts for a password.

```bash
docker compose exec backend python -m app.cli create-admin admin@example.com --name "Site Admin"
```

For a local backend, run the same command without `docker compose exec backend` from the
`backend` directory. Then select **Admin** on the app's login page and sign in.

- In **Doctors**, review pending registrations and approve or reject them. Open a doctor's
  record to set custom prescription access hours or disable prescription access.
- In **Prescription Access**, set the default hours for doctors without a custom schedule.
  Each schedule uses its selected time zone. Without a schedule, prescription access is closed.
- A doctor needs both an active patient grant and an open schedule to view saved prescriptions.

## Doctor accounts

Doctors sign up in the app (role "Doctor") and stay **pending** until an admin approves
their licence. Until then they can log in but see no patient data. Use the admin portal
or the following commands to manage verification:

```bash
docker compose exec backend python -m app.cli list-doctors
docker compose exec backend python -m app.cli approve-doctor doctor@example.com
docker compose exec backend python -m app.cli reject-doctor doctor@example.com
```

Patients choose which tests to share with which verified doctor, for 24 hours, 7 days or
30 days (`/api/auth/sharing`). Doctors only see patients with an active grant
(`/api/doctor/...`). A doctor can add a colleague (active straight away, same tests and end
date) or refer the patient (the patient must approve). Revoking a grant also ends any
colleague or referral access that came through it. Every view is written to the patient's
access log (`/api/auth/access-log`).

## Run locally (API on your machine, Postgres in Docker)

```bash
docker compose up -d db
cd backend
python -m venv .venv
.venv\Scripts\activate                # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload         # uses POSTGRES_HOST=localhost from .env
```

## Test

```bash
pip install -r requirements-dev.txt
pytest
```

Tests set `DATABASE_URL` to a temporary SQLite file, so they need neither Postgres nor Docker.

## Next steps
- Add **Alembic** for schema migrations once the schema starts changing in production
  (right now `create_all` creates missing tables on startup but does not alter existing ones).
