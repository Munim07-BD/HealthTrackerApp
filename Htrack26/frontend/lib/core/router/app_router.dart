import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/features/admin/presentation/pages/admin_accounts_pages.dart';
import 'package:htrack26/features/admin/presentation/pages/admin_activity_page.dart';
import 'package:htrack26/features/admin/presentation/pages/admin_dashboard_page.dart';
import 'package:htrack26/features/admin/presentation/pages/admin_doctor_page.dart';
import 'package:htrack26/features/admin/presentation/pages/admin_doctors_page.dart';
import 'package:htrack26/features/admin/presentation/pages/admin_patients_page.dart';
import 'package:htrack26/features/admin/presentation/pages/admin_prescription_access_page.dart';
import 'package:htrack26/features/auth/presentation/pages/auth_page.dart';
import 'package:htrack26/features/consultations/presentation/pages/consultations_page.dart';
import 'package:htrack26/features/dashboard/presentation/pages/dashboard_page.dart';
import 'package:htrack26/features/doctor/presentation/pages/doctor_account_pages.dart';
import 'package:htrack26/features/doctor/presentation/pages/doctor_patient_page.dart';
import 'package:htrack26/features/doctor/presentation/pages/doctor_patients_page.dart';
import 'package:htrack26/features/doctor/presentation/pages/doctor_prescriptions_page.dart';
import 'package:htrack26/features/doctor/presentation/pages/doctor_referrals_page.dart';
import 'package:htrack26/features/doctor/presentation/pages/doctor_test_page.dart';
import 'package:htrack26/features/patient/presentation/pages/patient_data_page.dart';
import 'package:htrack26/features/prescriptions/presentation/pages/prescriptions_page.dart';
import 'package:htrack26/features/reports/presentation/pages/reports_page.dart';
import 'package:htrack26/features/sharing/presentation/pages/sharing_page.dart';
import 'package:htrack26/shared/widgets/app_shell.dart';

/// Route paths used throughout the app.
class AppRoutes {
  AppRoutes._();

  static const String login = '/login';
  static const String register = '/register';
  static const String dashboard = '/';
  static const String reports = '/reports';
  static const String consultations = '/consultations';
  static const String prescriptions = '/prescriptions';
  static const String trends = '/trends';
  static const String history = '/history';
  static const String sharing = '/sharing';
  static const String profile = '/profile';

  static const String doctorHome = '/doctor';
  static const String doctorPending = '/doctor/pending';
  static const String doctorReferrals = '/doctor/referrals';
  static const String doctorProfile = '/doctor/profile';

  static const String adminHome = '/admin';
  static const String adminDoctors = '/admin/doctors';
  static const String adminPrescriptionAccess = '/admin/prescription-access';
  static const String adminPatients = '/admin/patients';
  static const String adminActivity = '/admin/activity';
  static const String adminAdmins = '/admin/admins';
  static const String adminAccount = '/admin/account';
}

String _homeFor(String role) => switch (role) {
      ApiService.roleAdmin => AppRoutes.adminHome,
      ApiService.roleDoctor => AppRoutes.doctorHome,
      _ => AppRoutes.dashboard,
    };

/// Keeps each role in its own part of the app, and unverified doctors on the
/// "verification pending" screen.
Future<String?> _redirect(String path) async {
  final public = path == AppRoutes.login || path == AppRoutes.register;
  final role = await ApiService.restoreSession();
  if (role == null) return public ? null : AppRoutes.login;
  // Already logged in (e.g. the app was reopened): skip the login page.
  if (public) return _homeFor(role);

  final inAdminArea = path == AppRoutes.adminHome || path.startsWith('/admin/');
  if (role == ApiService.roleAdmin) return inAdminArea ? null : AppRoutes.adminHome;
  if (inAdminArea) return _homeFor(role);

  final inDoctorArea = path == AppRoutes.doctorHome || path.startsWith('/doctor/');
  if (role != ApiService.roleDoctor) {
    return inDoctorArea ? AppRoutes.dashboard : null;
  }
  if (!inDoctorArea) return AppRoutes.doctorHome;

  final doctor = await ApiService.getSavedDoctor();
  final verified = doctor?['verification_status'] == 'approved';
  if (!verified && path != AppRoutes.doctorPending) return AppRoutes.doctorPending;
  if (verified && path == AppRoutes.doctorPending) return AppRoutes.doctorHome;
  return null;
}

GoRoute _patientPage(String path, int index, GoRouterWidgetBuilder page) => GoRoute(
      path: path,
      builder: (context, state) => HtrackShell(
        selectedIndex: index,
        child: page(context, state),
      ),
    );

GoRoute _doctorPage(
  String path,
  int index,
  GoRouterWidgetBuilder page, {
  String? title,
  String Function(GoRouterState state)? back,
}) =>
    GoRoute(
      path: path,
      builder: (context, state) => HtrackShell(
        selectedIndex: index,
        destinations: doctorDestinations,
        title: title,
        backRoute: back?.call(state),
        child: page(context, state),
      ),
    );

GoRoute _adminPage(
  String path,
  int index,
  GoRouterWidgetBuilder page, {
  String? title,
  String? back,
}) =>
    GoRoute(
      path: path,
      builder: (context, state) => HtrackShell(
        selectedIndex: index,
        destinations: adminDestinations,
        title: title,
        backRoute: back,
        child: page(context, state),
      ),
    );

int _patientId(GoRouterState state) => int.tryParse(state.pathParameters['id'] ?? '') ?? 0;

final GoRouter appRouter = GoRouter(
  initialLocation: AppRoutes.login,
  redirect: (context, state) => _redirect(state.uri.path),
  routes: [
    GoRoute(
      path: AppRoutes.login,
      builder: (context, state) => const AuthPage(),
    ),
    GoRoute(
      path: AppRoutes.register,
      builder: (context, state) => const AuthPage(),
    ),

    // Patient
    _patientPage(AppRoutes.dashboard, 0, (_, _) => const DashboardPage()),
    _patientPage(AppRoutes.reports, 1, (_, _) => const ReportsPage()),
    _patientPage(AppRoutes.consultations, 2, (_, _) => const ConsultationsPage()),
    _patientPage(AppRoutes.prescriptions, 3, (_, _) => const PrescriptionsPage()),
    _patientPage(AppRoutes.trends, 4, (_, state) => PatientDataPage(
      mode: 'results',
      reportId: int.tryParse(state.uri.queryParameters['report'] ?? ''),
    )),
    _patientPage(AppRoutes.history, 5, (_, _) => const PatientDataPage(mode: 'history')),
    _patientPage(AppRoutes.sharing, 6, (_, state) => SharingPage(
      specialty: state.uri.queryParameters['specialty'],
    )),
    _patientPage(AppRoutes.profile, 7, (_, _) => const PatientDataPage(mode: 'profile')),

    // Doctor
    GoRoute(
      path: AppRoutes.doctorPending,
      builder: (context, state) => const DoctorPendingPage(),
    ),
    _doctorPage(AppRoutes.doctorHome, 0, (_, _) => const DoctorPatientsPage()),
    _doctorPage(AppRoutes.doctorReferrals, 1, (_, _) => const DoctorReferralsPage()),
    _doctorPage(AppRoutes.doctorProfile, 2, (_, _) => const DoctorProfilePage()),
    _doctorPage(
      '/doctor/patients/:id',
      0,
      (_, state) => DoctorPatientPage(
        key: ValueKey('patient-${_patientId(state)}'),
        patientId: _patientId(state),
      ),
      title: 'Patient',
      back: (_) => AppRoutes.doctorHome,
    ),
    _doctorPage(
      '/doctor/patients/:id/test',
      0,
      (_, state) => DoctorTestPage(
        key: ValueKey('test-${_patientId(state)}-${state.uri.queryParameters['name']}'),
        patientId: _patientId(state),
        testName: state.uri.queryParameters['name'] ?? '',
      ),
      title: 'Test graph',
      back: (state) => '/doctor/patients/${_patientId(state)}',
    ),
    _doctorPage(
      '/doctor/patients/:id/prescriptions',
      0,
      (_, state) => DoctorPrescriptionsPage(
        key: ValueKey('prescriptions-${_patientId(state)}'),
        patientId: _patientId(state),
      ),
      title: 'Prescriptions',
      back: (state) => '/doctor/patients/${_patientId(state)}',
    ),

    // Admin
    _adminPage(AppRoutes.adminHome, 0, (_, _) => const AdminDashboardPage()),
    _adminPage(AppRoutes.adminDoctors, 1, (_, state) {
      final status = state.uri.queryParameters['status'] ?? 'pending';
      return AdminDoctorsPage(key: ValueKey('doctors-$status'), initialStatus: status);
    }),
    _adminPage(
      '/admin/doctors/:id',
      1,
      (_, state) => AdminDoctorPage(
        key: ValueKey('admin-doctor-${_patientId(state)}'),
        doctorId: _patientId(state),
      ),
      title: 'Doctor',
      back: AppRoutes.adminDoctors,
    ),
    _adminPage(AppRoutes.adminPrescriptionAccess, 2, (_, _) => const AdminPrescriptionAccessPage()),
    _adminPage(AppRoutes.adminPatients, 3, (_, _) => const AdminPatientsPage()),
    _adminPage(
      '/admin/patients/:id',
      3,
      (_, state) => AdminPatientPage(
        key: ValueKey('admin-patient-${_patientId(state)}'),
        patientId: _patientId(state),
      ),
      title: 'Patient',
      back: AppRoutes.adminPatients,
    ),
    _adminPage(AppRoutes.adminActivity, 4, (_, _) => const AdminActivityPage()),
    _adminPage(AppRoutes.adminAdmins, 5, (_, _) => const AdminAdminsPage()),
    _adminPage(AppRoutes.adminAccount, 6, (_, _) => const AdminAccountPage()),
  ],
);
