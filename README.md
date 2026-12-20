# Htrack26 – Health Tracker

Htrack26 is a health record app for **Android and the web** with separate portals for **patients, doctors and admins**.
Patients upload lab reports, follow their results over time and decide which doctor may see which tests.
Doctors review the results patients share with them, and admins verify doctors and control their access to records.

## Features

- **Lab report reading.** Upload a PDF or photo of a lab report. The values are read offline and doubtful values are flagged for the patient to check before saving.
- **Health trends.** Every test is charted over time. Rule-based checks flag rising, falling, sudden or out-of-range results and suggest a doctor specialty.
- **Patient-controlled sharing.** Patients choose the doctor, the tests and how long access lasts, can revoke it at any time, and see every view in an access log.
- **Doctor portal.** Verified doctors see shared results with graphs, keep private notes, and refer patients or add colleagues (with the patient's approval).
- **Admin portal.** Admins verify doctors, manage accounts and set the hours in which each doctor may open prescriptions and medical reports. Admins cannot see medical records.
- **Prescription Reader.** Reads a typed or handwritten prescription photo offline and matches the medicines against a catalog of 21,714 brands sold in Bangladesh.
- **Security.** scrypt password hashing, hashed session tokens, login rate limits and AES-256-GCM encryption of uploaded reports.

## Tech stack

| Part | Technology |
|---|---|
| App | Flutter (Dart), Material 3, go_router, fl_chart |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Pydantic |
| Database | PostgreSQL 17 (SSL-only connections) |
| Document reading | pdfplumber, RapidOCR, Tesseract, a custom CRNN + CTC handwriting model (ONNX) |
| Running | Docker Compose |

## Repository layout

```
HealthTrackerApp/
├── Htrack26/
│   ├── frontend/            Flutter app (Android + web)       → frontend/README.md
│   ├── backend/             FastAPI REST API                   → backend/README.md
│   ├── ml/
│   │   ├── handwriting_ocr/ Training script for the handwriting model
│   │   └── medicines/       Builds the medicine catalog from the BD Medicines CSVs
│   ├── docker/postgres/     PostgreSQL init script (TLS-only connections)
│   └── docker-compose.yml   PostgreSQL + backend
├── BD Medicines/                                  Medicine catalog source data (CSV)
├── Doctor’s Handwritten Prescription BD dataset/  Handwriting training data
├── RxHand Original/, RxHandBD/                    Handwriting training data
└── Htrack26-*.pdf                                 Earlier project documents
```

## Getting started

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and the [Flutter SDK](https://docs.flutter.dev/get-started/install).

**1. Configure the backend**

```bash
cd Htrack26
cp backend/.env.example backend/.env    # then set a strong POSTGRES_PASSWORD
```

**2. Start PostgreSQL and the API**

```bash
docker compose up -d --build     # API docs: http://localhost:8000/docs
```

**3. Create the first admin account**

```bash
docker compose exec backend python -m app.cli create-admin admin@example.com --name "Admin"
```

**4. Run the app**

```bash
cd frontend
flutter pub get
flutter run -d chrome --dart-define=API_BASE_URL=http://127.0.0.1:8000
```

### Android

Build an APK that talks to your backend. Use your computer's local IP address on the same Wi-Fi, or an HTTPS address if the backend is reachable from the internet:

```bash
cd Htrack26/frontend
flutter build apk --release --dart-define=API_BASE_URL=http://<your-pc-ip>:8000
```

The APK is written to `build/app/outputs/flutter-apk/app-release.apk`.

### Tests

```bash
cd Htrack26/backend
pip install -r requirements-dev.txt
pytest
```

The backend tests run on SQLite, so they need no PostgreSQL.

## Datasets

The medicine catalog and the handwriting model were built from these public datasets, which are included in this repository:

- **BD Medicines**: medicines sold in Bangladesh (brands, generics, manufacturers, drug classes)
- **Doctor's Handwritten Prescription BD dataset**: handwritten medicine-name word images
- **RxHand** and **RxHandBD**: handwritten prescription word images

They belong to their original authors and remain under their original licences. Please check each dataset's source before reusing it.

## Team

| Member | ID | Contribution |
|---|---|---|
| Avishek Mallick | 2131534642 | Patient portal |
| Mustaba Munim Ahsan | 2221201642 | Doctor portal and Admin portal |
| Anindya Shome | 2231894042 | Lab test names, report reader, security, charts and review pages |

Built as a university software project at North South University.
