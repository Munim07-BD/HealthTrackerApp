# Htrack26 Frontend (Flutter)

Patient-facing app for the Htrack26 health tracker (Web + Android).

## Structure (feature-first)

```
lib/
├── main.dart                     # Entry point – runApp()
├── app.dart                      # MaterialApp.router (theme + router)
├── core/                         # App-wide, feature-agnostic code
│   ├── constants/api_constants.dart
│   ├── router/app_router.dart    # GoRouter config + AppRoutes paths
│   ├── services/api_service.dart # HTTP client for the backend API
│   └── theme/app_theme.dart
├── shared/
│   └── widgets/                  # Reusable widgets (app shell, placeholders)
└── features/                     # One folder per feature
    ├── auth/presentation/pages/
    ├── dashboard/presentation/pages/
    ├── reports/presentation/pages/
    ├── consultations/presentation/pages/
    ├── prescriptions/presentation/pages/
    └── patient/presentation/{pages,widgets}/   # trends, history, profile
```

Each feature can grow `data/` (models, repositories) and `domain/` folders
alongside `presentation/` when it needs them.

## Run

```bash
cd frontend
flutter pub get
flutter run -d chrome
```

The backend URL defaults to `http://127.0.0.1:8000`. Override it without
editing code:

```bash
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000   # Android emulator
```
