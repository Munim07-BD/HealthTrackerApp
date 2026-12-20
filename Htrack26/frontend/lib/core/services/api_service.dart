import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:htrack26/core/constants/api_constants.dart';

class ApiService {
  static const String baseUrl = ApiConstants.baseUrl;

  static const String _tokenKey = ApiConstants.tokenStorageKey;
  static const String _patientKey = ApiConstants.patientStorageKey;
  static const String _doctorKey = ApiConstants.doctorStorageKey;
  static const String _adminKey = ApiConstants.adminStorageKey;
  static const String _roleKey = ApiConstants.roleStorageKey;

  /// Left by the removed researcher portal; cleared if still saved on a device.
  static const String _removedResearcherRole = 'researcher';
  static const String _removedResearcherKey = 'htrack26_researcher';

  static const String rolePatient = 'patient';
  static const String roleDoctor = 'doctor';
  static const String roleAdmin = 'admin';

  /// Where each role's account is saved locally.
  static const Map<String, String> _accountKeys = {
    rolePatient: _patientKey,
    roleDoctor: _doctorKey,
    roleAdmin: _adminKey,
  };

  /// `/api/<path>` that checks a saved session, for each role.
  static const Map<String, String> _mePaths = {
    rolePatient: 'auth/me',
    roleDoctor: 'doctor/auth/me',
    roleAdmin: 'admin/auth/me',
  };

  // SESSION

  /// Saves a patient, doctor or admin login response. Doctor and admin
  /// responses carry `role` and their account under `doctor` / `admin`.
  static Future<void> saveSession(Map<String, dynamic> response) async {
    final token = response['access_token'];
    final role = const [roleDoctor, roleAdmin].contains(response['role'])
        ? response['role'] as String
        : rolePatient;
    final account = response[role];

    if (token is! String || token.isEmpty || account is! Map) {
      throw Exception('Login response is missing session information.');
    }

    final prefs = await SharedPreferences.getInstance();
    await clearSession();
    _restoredRole = Future.value(role);
    await prefs.setString(_tokenKey, token);
    await prefs.setString(_roleKey, role);
    await prefs.setString(_accountKeys[role]!, jsonEncode(account));
  }

  static Future<String?>? _restoredRole;

  /// Checks the saved session once per app launch, so reopening the app
  /// (even after Android closed it in the background) keeps the user logged in.
  /// Only a session the server rejects is cleared; when offline it is kept.
  static Future<String?> restoreSession() => _restoredRole ??= _checkSavedSession();

  static Future<String?> _checkSavedSession() async {
    final prefs = await SharedPreferences.getInstance();
    // The researcher portal was removed, so an old researcher session on this
    // device is simply signed out.
    if (prefs.getString(_roleKey) == _removedResearcherRole) {
      await clearSession();
      return null;
    }
    final role = await getRole();
    if (role == null) return null;
    try {
      final response = await http
          .get(
            Uri.parse('$baseUrl/api/${_mePaths[role]}'),
            headers: await _authHeaders(),
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode == 401) {
        await clearSession();
        return null;
      }
      if (role != rolePatient && response.statusCode == 200) {
        final account = jsonDecode(response.body)[role];
        if (account is Map) {
          final prefs = await SharedPreferences.getInstance();
          await prefs.setString(_accountKeys[role]!, jsonEncode(account));
        }
      }
    } catch (_) {
      // Backend unreachable: keep the session and let pages show the error.
    }
    return role;
  }

  /// Keeps the locally saved patient (e.g. the name on the dashboard) in sync.
  static Future<void> updateSavedPatient(Map<String, dynamic> patient) async {
    final current = await getSavedPatient() ?? {};
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_patientKey, jsonEncode({...current, ...patient}));
  }

  static Future<String?> getRole() async {
    final prefs = await SharedPreferences.getInstance();
    if (prefs.getString(_tokenKey) == null) return null;
    final role = prefs.getString(_roleKey);
    return _accountKeys.containsKey(role) ? role : rolePatient;
  }

  static Future<Map<String, dynamic>?> _getSaved(String key) async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(key);
    if (saved == null) return null;
    final decoded = jsonDecode(saved);
    return decoded is Map<String, dynamic> ? decoded : null;
  }

  static Future<Map<String, dynamic>?> getSavedDoctor() => _getSaved(_doctorKey);

  static Future<Map<String, dynamic>?> getSavedAdmin() => _getSaved(_adminKey);

  /// Re-reads the doctor's account (e.g. to see if verification was approved).
  static Future<Map<String, dynamic>> refreshDoctor() async {
    final response = await doctorRequest('auth/me');
    final doctor = response['doctor'];
    if (doctor is! Map) throw Exception('Unexpected doctor response.');
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_doctorKey, jsonEncode(doctor));
    return Map<String, dynamic>.from(doctor);
  }

  static Future<String?> getAccessToken() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_tokenKey);
  }

  static Future<Map<String, dynamic>?> getSavedPatient() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_patientKey);

    if (saved == null) return null;

    final decoded = jsonDecode(saved);
    if (decoded is! Map<String, dynamic>) return null;

    return decoded;
  }

  /// Roles whose current terms were accepted in this session (see TermsGate).
  static final Set<String> acceptedTerms = {};

  /// Unread notification count last shown by the bell in this session.
  static int? lastUnreadSeen;

  static Future<void> clearSession() async {
    _restoredRole = null;
    acceptedTerms.clear();
    lastUnreadSeen = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_tokenKey);
    await prefs.remove(_patientKey);
    await prefs.remove(_doctorKey);
    await prefs.remove(_adminKey);
    await prefs.remove(_removedResearcherKey);
    await prefs.remove(_roleKey);
  }

  static Future<Map<String, String>> _authHeaders() async {
    final token = await getAccessToken();

    if (token == null || token.isEmpty) {
      throw Exception('Please log in again to continue.');
    }

    return {
      'Authorization': 'Bearer $token',
      'Content-Type': 'application/json',
    };
  }

  // RESPONSE HANDLING

  static Map<String, dynamic> _decodeResponse(http.Response response) {
    dynamic decoded;

    try {
      decoded = jsonDecode(response.body);
    } catch (_) {
      throw Exception('The backend returned an invalid response.');
    }

    if (response.statusCode < 200 || response.statusCode >= 300) {
      final detail = decoded is Map<String, dynamic> ? decoded['detail'] : null;
      throw Exception(_readableError(detail));
    }

    if (decoded is! Map<String, dynamic>) {
      throw Exception('Unexpected response from the backend.');
    }

    return decoded;
  }

  /// Turns FastAPI's validation error list into one short readable line,
  /// e.g. "Date of birth: Input should be a valid date".
  static String _readableError(Object? detail) {
    if (detail is String && detail.isNotEmpty) return detail;
    if (detail is List && detail.isNotEmpty) {
      return detail.map((item) {
        if (item is! Map) return '$item';
        final loc = item['loc'];
        final field = loc is List && loc.isNotEmpty ? '${loc.last}' : '';
        final label = field.isEmpty || field == 'body'
            ? ''
            : '${field[0].toUpperCase()}${field.substring(1).replaceAll('_', ' ')}: ';
        final msg = '${item['msg'] ?? 'Invalid value'}'.replaceFirst('Value error, ', '');
        return '$label$msg';
      }).join('\n');
    }
    return 'Request failed.';
  }

  static MediaType _getMediaType(String fileName) {
    final extension = fileName.split('.').last.toLowerCase();

    switch (extension) {
      case 'pdf':
        return MediaType('application', 'pdf');
      case 'jpg':
      case 'jpeg':
        return MediaType('image', 'jpeg');
      case 'png':
        return MediaType('image', 'png');
      case 'webp':
        return MediaType('image', 'webp');
      default:
        throw Exception('Unsupported report file type.');
    }
  }

  // AUTHENTICATION

  static Future<Map<String, dynamic>> registerPatientAccount({
    required String fullName,
    String? email,
    String? phone,
    required String password,
  }) async {
    final response = await http
        .post(
          Uri.parse('$baseUrl/api/auth/register'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'full_name': fullName.trim(),
            'email': email?.trim().isEmpty == true ? null : email?.trim(),
            'phone': phone?.trim().isEmpty == true ? null : phone?.trim(),
            'password': password,
          }),
        )
        .timeout(const Duration(seconds: 20));

    return _decodeResponse(response);
  }

  static Future<Map<String, dynamic>> loginPatient({
    required String patientCode,
    required String password,
  }) async {
    final response = await http
        .post(
          Uri.parse('$baseUrl/api/auth/login'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'patient_code': patientCode.trim().toUpperCase(),
            'password': password,
          }),
        )
        .timeout(const Duration(seconds: 20));

    return _decodeResponse(response);
  }

  // HEALTH CHECK

  static Future<Map<String, dynamic>> checkHealth() async {
    try {
      final response = await http
          .get(Uri.parse('$baseUrl/api/health'))
          .timeout(const Duration(seconds: 10));

      return _decodeResponse(response);
    } catch (error) {
      throw Exception('Unable to connect to Htrack26 backend: $error');
    }
  }

  // MEDICAL REPORTS

  static Future<List<Map<String, dynamic>>> getPatientReports(
    int patientId,
  ) async {
    final response = await http
        .get(
          Uri.parse('$baseUrl/api/patients/$patientId/reports'),
          headers: await _authHeaders(),
        )
        .timeout(const Duration(seconds: 15));

    final data = _decodeResponse(response);
    final reports = data['reports'];

    if (reports is! List) {
      throw Exception('Unexpected medical reports response.');
    }

    return reports.whereType<Map<String, dynamic>>().toList();
  }

  static Future<Map<String, dynamic>> uploadPatientReport({
    required int patientId,
    required String fileName,
    required Uint8List bytes,
  }) async {
    final token = await getAccessToken();

    if (token == null || token.isEmpty) {
      throw Exception('Please log in again to continue.');
    }

    final request = http.MultipartRequest(
      'POST',
      Uri.parse('$baseUrl/api/patients/$patientId/reports'),
    );

    request.headers['Authorization'] = 'Bearer $token';

    request.files.add(
      http.MultipartFile.fromBytes(
        'file',
        bytes,
        filename: fileName,
        contentType: _getMediaType(fileName),
      ),
    );

    final streamedResponse = await request.send().timeout(
      const Duration(seconds: 60),
    );

    final response = await http.Response.fromStream(streamedResponse);

    return _decodeResponse(response);
  }

  static Future<Uint8List> getPatientReportFile({
    required int patientId,
    required int reportId,
  }) async {
    final response = await http
        .get(
          Uri.parse('$baseUrl/api/patients/$patientId/reports/$reportId/view'),
          headers: await _authHeaders(),
        )
        .timeout(const Duration(seconds: 30));

    if (response.statusCode < 200 || response.statusCode >= 300) {
      _decodeResponse(response);
    }

    return response.bodyBytes;
  }

  /// A shared patient's report file, for a doctor with report access open right now.
  static Future<Uint8List> getDoctorReportFile({
    required int patientId,
    required int reportId,
  }) async {
    final response = await http
        .get(
          Uri.parse('$baseUrl/api/doctor/patients/$patientId/reports/$reportId/view'),
          headers: await _authHeaders(),
        )
        .timeout(const Duration(seconds: 30));

    if (response.statusCode < 200 || response.statusCode >= 300) {
      _decodeResponse(response);
    }

    return response.bodyBytes;
  }

  /// The logged-in patient's numeric id.
  static Future<int> currentPatientId() async {
    final patient = await getSavedPatient();
    final id = int.tryParse('${patient?['id'] ?? patient?['patient_id']}');
    if (id == null) throw Exception('Please log in again to continue.');
    return id;
  }

  /// Deletes a report file and the test values saved from it.
  static Future<Map<String, dynamic>> deletePatientReport({
    required int patientId,
    required int reportId,
  }) =>
      _authorizedRequest('/api/patients/$patientId/reports/$reportId', method: 'DELETE');

  // MEDICINE CATALOG (BD Medicines dataset)

  static Future<Map<String, dynamic>> _medicineGet(
    String path, {
    required bool doctor,
    Map<String, String>? query,
  }) async {
    final uri = Uri.parse('$baseUrl/api/${doctor ? 'doctor' : 'auth'}/medicines$path')
        .replace(queryParameters: query);
    final response = await http
        .get(uri, headers: await _authHeaders())
        .timeout(const Duration(seconds: 30));
    return _decodeResponse(response);
  }

  static Future<Map<String, dynamic>> getMedicineOverview({bool doctor = false}) =>
      _medicineGet('', doctor: doctor);

  static Future<Map<String, dynamic>> searchMedicines(String query, {bool doctor = false}) =>
      _medicineGet('/search', doctor: doctor, query: {'q': query, 'limit': '40'});

  static Future<Map<String, dynamic>> getMedicine(int brandId, {bool doctor = false}) =>
      _medicineGet('/$brandId', doctor: doctor);

  static Future<Map<String, dynamic>> getGeneric(int genericId, {bool doctor = false}) =>
      _medicineGet('/generics/$genericId', doctor: doctor);

  // PRESCRIPTIONS

  /// Reads medicine names from a photo of a handwritten prescription with the
  /// offline handwriting model. The photo is not stored.
  static Future<Map<String, dynamic>> readHandwrittenPrescription({
    required String fileName,
    required Uint8List bytes,
    bool doctor = false,
  }) async {
    final token = await getAccessToken();

    if (token == null || token.isEmpty) {
      throw Exception('Please log in again to continue.');
    }

    final request = http.MultipartRequest(
      'POST',
      Uri.parse(
        '$baseUrl/api/${doctor ? 'doctor' : 'auth'}/prescriptions/read-handwriting',
      ),
    );
    request.headers['Authorization'] = 'Bearer $token';
    request.files.add(
      http.MultipartFile.fromBytes(
        'file',
        bytes,
        filename: fileName,
        contentType: _getMediaType(fileName),
      ),
    );

    final streamedResponse = await request.send().timeout(
      const Duration(seconds: 180),
    );
    return _decodeResponse(await http.Response.fromStream(streamedResponse));
  }

  static Future<Map<String, dynamic>> getPatientPrescriptions(
    int patientId, {
    int limit = 20,
    int offset = 0,
  }) async {
    final uri = Uri.parse('$baseUrl/api/patients/$patientId/prescriptions')
        .replace(
          queryParameters: {
            'limit': limit.toString(),
            'offset': offset.toString(),
          },
        );

    final response = await http
        .get(uri, headers: await _authHeaders())
        .timeout(const Duration(seconds: 15));

    final data = _decodeResponse(response);
    final prescriptions = data['prescriptions'];

    if (prescriptions is! List) {
      throw Exception('Unexpected prescriptions response.');
    }

    return {
      ...data,
      'prescriptions': prescriptions.whereType<Map<String, dynamic>>().toList(),
    };
  }

  // CONSULTATIONS

  static Future<Map<String, dynamic>> getPatientConsultations(
    int patientId, {
    int limit = 20,
    int offset = 0,
  }) async {
    final uri = Uri.parse('$baseUrl/api/patients/$patientId/consultations')
        .replace(
          queryParameters: {
            'limit': limit.toString(),
            'offset': offset.toString(),
          },
        );

    final response = await http
        .get(uri, headers: await _authHeaders())
        .timeout(const Duration(seconds: 15));

    final data = _decodeResponse(response);
    final consultations = data['consultations'];

    if (consultations is! List) {
      throw Exception('Unexpected consultations response.');
    }

    return {
      ...data,
      'consultations': consultations.whereType<Map<String, dynamic>>().toList(),
    };
  }

  static Future<Map<String, dynamic>> createConsultation({
    required int patientId,
    required String doctorName,
    required String consultationDate,
    required String reason,
  }) async {
    final response = await http
        .post(
          Uri.parse('$baseUrl/api/consultations'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'patient_id': patientId,
            'doctor_name': doctorName.trim(),
            'consultation_date': consultationDate,
            'reason': reason.trim(),
            'status': 'scheduled',
          }),
        )
        .timeout(const Duration(seconds: 20));

    return _decodeResponse(response);
  }

  static Future<Map<String, dynamic>> updateConsultationStatus({
    required int consultationId,
    required String status,
  }) async {
    final response = await http
        .put(
          Uri.parse('$baseUrl/api/consultations/$consultationId'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'status': status}),
        )
        .timeout(const Duration(seconds: 20));

    return _decodeResponse(response);
  }
  static Future<Map<String, dynamic>> patientRequest(
    String path, {
    String method = 'GET',
    Map<String, dynamic>? body,
    Map<String, String>? query,
  }) =>
      _authorizedRequest('/api/auth/$path', method: method, body: body, query: query);

  /// Calls `/api/doctor/<path>` with the logged-in doctor's token.
  static Future<Map<String, dynamic>> doctorRequest(
    String path, {
    String method = 'GET',
    Map<String, dynamic>? body,
    Map<String, String>? query,
  }) =>
      _authorizedRequest('/api/doctor/$path', method: method, body: body, query: query);

  /// Calls `/api/admin/<path>` with the logged-in admin's token.
  static Future<Map<String, dynamic>> adminRequest(
    String path, {
    String method = 'GET',
    Map<String, dynamic>? body,
    Map<String, String>? query,
  }) =>
      _authorizedRequest('/api/admin/$path', method: method, body: body, query: query);

  static Future<Map<String, dynamic>> _authorizedRequest(
    String path, {
    required String method,
    Map<String, dynamic>? body,
    Map<String, String>? query,
  }) async {
    final params = {...?query}..removeWhere((_, value) => value.trim().isEmpty);
    final uri = Uri.parse('$baseUrl$path')
        .replace(queryParameters: params.isEmpty ? null : params);
    final request = http.Request(method, uri);
    request.headers.addAll(await _authHeaders());
    if (body != null) request.body = jsonEncode(body);
    final streamed = await request.send().timeout(const Duration(seconds: 60));
    return _decodeResponse(await http.Response.fromStream(streamed));
  }

  // DOCTOR ACCOUNTS

  static Future<List<String>> getSpecialties() async {
    final response = await http
        .get(Uri.parse('$baseUrl/api/doctor/auth/specialties'))
        .timeout(const Duration(seconds: 15));
    final list = _decodeResponse(response)['specialties'];
    return list is List ? list.map((s) => '$s').toList() : <String>[];
  }

  static Future<Map<String, dynamic>> registerDoctorAccount({
    required String fullName,
    required String email,
    String? phone,
    required String specialty,
    required String licenceNumber,
    required String password,
  }) async {
    final response = await http
        .post(
          Uri.parse('$baseUrl/api/doctor/auth/register'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'full_name': fullName.trim(),
            'email': email.trim(),
            'phone': phone?.trim().isEmpty == true ? null : phone?.trim(),
            'specialty': specialty,
            'licence_number': licenceNumber.trim(),
            'password': password,
          }),
        )
        .timeout(const Duration(seconds: 20));
    return _decodeResponse(response);
  }

  static Future<Map<String, dynamic>> loginDoctor({
    required String email,
    required String password,
  }) async {
    final response = await http
        .post(
          Uri.parse('$baseUrl/api/doctor/auth/login'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'email': email.trim(), 'password': password}),
        )
        .timeout(const Duration(seconds: 20));
    return _decodeResponse(response);
  }

  // ADMIN ACCOUNTS (no self-registration: admins are created by other admins)

  static Future<Map<String, dynamic>> registerAdmin({
    required String fullName,
    required String email,
    required String password,
  }) async {
    final response = await http
        .post(
          Uri.parse('$baseUrl/api/admin/auth/register'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'full_name': fullName,
            'email': email,
            'password': password,
          }),
        )
        .timeout(const Duration(seconds: 20));
    return _decodeResponse(response);
  }

  static Future<Map<String, dynamic>> loginAdmin({
    required String email,
    required String password,
  }) async {
    final response = await http
        .post(
          Uri.parse('$baseUrl/api/admin/auth/login'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'email': email.trim(), 'password': password}),
        )
        .timeout(const Duration(seconds: 20));
    return _decodeResponse(response);
  }

  /// Ends the session on the server, and always clears it locally, even if
  /// the server says the session had already expired.
  static Future<void> logout() async {
    try {
      final role = await getRole();
      if (role == roleDoctor) {
        await doctorRequest('auth/logout', method: 'POST');
      } else if (role == roleAdmin) {
        await adminRequest('auth/logout', method: 'POST');
      } else {
        await patientRequest('logout', method: 'POST');
      }
    } finally {
      await clearSession();
    }
  }
}
