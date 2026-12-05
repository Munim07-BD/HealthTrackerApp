/// Central place for backend connection settings.
///
/// Override the base URL at build/run time without editing code:
///   flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
class ApiConstants {
  ApiConstants._();

  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://127.0.0.1:8000',
  );

  static const String tokenStorageKey = 'htrack26_access_token';
  static const String patientStorageKey = 'htrack26_patient';
  static const String doctorStorageKey = 'htrack26_doctor';
  static const String adminStorageKey = 'htrack26_admin';
  static const String roleStorageKey = 'htrack26_role';
}
