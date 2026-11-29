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

  // SESSION

  static Future<void> saveSession(Map<String, dynamic> response) async {
    final token = response['access_token'];
    final patient = response['patient'];

    if (token is! String || token.isEmpty || patient is! Map) {
      throw Exception('Login response is missing session information.');
    }

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_tokenKey, token);
    await prefs.setString(_patientKey, jsonEncode(patient));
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

  static Future<void> clearSession() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_tokenKey);
    await prefs.remove(_patientKey);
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
      final message = decoded is Map<String, dynamic>
          ? decoded['detail']?.toString() ?? 'Request failed.'
          : 'Request failed.';

      throw Exception(message);
    }

    if (decoded is! Map<String, dynamic>) {
      throw Exception('Unexpected response from the backend.');
    }

    return decoded;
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

  // PATIENTS

  static Future<List<Map<String, dynamic>>> getPatients() async {
    final response = await http
        .get(Uri.parse('$baseUrl/api/patients'))
        .timeout(const Duration(seconds: 15));

    final data = _decodeResponse(response);
    final patients = data['patients'];

    if (patients is! List) {
      throw Exception('Unexpected patient list response.');
    }

    return patients.whereType<Map<String, dynamic>>().toList();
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

  // PRESCRIPTIONS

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
  static Future<Map<String, dynamic>> patientRequest(String path, {String method = 'GET', Map<String, dynamic>? body}) async {
    final request = http.Request(method, Uri.parse('$baseUrl/api/auth/$path'));
    request.headers.addAll(await _authHeaders());
    if (body != null) request.body = jsonEncode(body);
    return _decodeResponse(await http.Response.fromStream(await request.send()).timeout(const Duration(seconds: 60)));
  }

  static Future<void> logout() async {
    await patientRequest('logout', method: 'POST');
    await clearSession();
  }
}
