# Htrack26 – Health Tracker

Monorepo for the Htrack26 health tracking platform.

```
Htrack26/
├── frontend/            # Flutter app (Web + Android)               → frontend/README.md
├── backend/             # FastAPI + SQLAlchemy REST API             → backend/README.md
├── docker/postgres/     # Postgres init script (TLS-only connections)
├── docker-compose.yml   # PostgreSQL + backend
└── .gitignore           # Shared OS/editor ignores (each app has its own too)
```

## Quick start

**1. Configure the backend**

```bash
cp backend/.env.example backend/.env    # then set a strong POSTGRES_PASSWORD
```

**2. Start PostgreSQL + API**

```bash
docker compose up -d --build     # API: http://localhost:8000/docs
docker compose logs -f           # follow logs
docker compose down              # stop (database is kept in the pgdata volume)
```

**3. Run the Flutter app** (in a second terminal)

```bash
cd frontend
flutter pub get
flutter run -d chrome
```
