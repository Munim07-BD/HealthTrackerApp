import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/features/admin/presentation/pages/admin_accounts_pages.dart';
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
import 'package:htrack26/features/doctor/presentation/pages/doctor_reports_page.dart';
import 'package:htrack26/features/doctor/presentation/pages/doctor_test_page.dart';
import 'package:htrack26/features/notifications/presentation/pages/notifications_page.dart';
import 'package:htrack26/features/patient/presentation/pages/patient_data_page.dart';
import 'package:htrack26/features/patient/presentation/pages/test_detail_page.dart';
import 'package:htrack26/features/medicines/presentation/pages/medicine_pages.dart';
import 'package:htrack26/features/prescriptions/presentation/pages/prescription_reader_page.dart';
import 'package:htrack26/features/prescriptions/presentation/pages/prescriptions_page.dart';
import 'package:htrack26/features/reports/presentation/pages/report_detail_page.dart';
import 'package:htrack26/features/reports/presentation/pages/report_review_page.dart';
import 'package:htrack26/features/reports/presentation/pages/reports_page.dart';
import 'package:htrack26/features/sharing/presentation/pages/sharing_page.dart';
import 'package:htrack26/shared/widgets/account_widgets.dart';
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
  static const String prescriptionReader = '/prescriptions/read';
  static const String trends = '/trends';
  static const String history = '/history';
  static const String sharing = '/sharing';
  static const String profile = '/profile';
  static const String notifications = '/notifications';

  static const String doctorHome = '/doctor';
  static const String doctorPending = '/doctor/pending';
  static const String doctorReferrals = '/doctor/referrals';
  static const String doctorProfile = '/doctor/profile';
  static const String doctorNotifications = '/doctor/notifications';
  static const String doctorPrescriptionReader = '/doctor/prescription-reader';

  static const String adminHome = '/admin';
  static const String adminDoctors = '/admin/doctors';
  static const String adminPrescriptionAccess = '/admin/prescription-access';
  static const String adminPatients = '/admin/patients';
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

GoRoute _patientDetail(String path, int index, String title, String back, GoRouterWidgetBuilder page) =>
    GoRoute(
      path: path,
      builder: (context, state) => HtrackShell(
        selectedIndex: index,
        title: title,
        backRoute: back,
        child: page(context, state),
      ),
    );

int _routeId(GoRouterState state) => int.tryParse(state.pathParameters['id'] ?? '') ?? 0;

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
    _patientDetail('/reports/:id', 1, 'Report', AppRoutes.reports,
        (_, state) => ReportDetailPage(key: ValueKey('report-${_routeId(state)}'), reportId: _routeId(state))),
    _patientDetail('/reports/:id/review', 1, 'Review test values', AppRoutes.reports,
        (_, state) => ReportReviewPage(key: ValueKey('review-${_routeId(state)}'), reportId: _routeId(state))),
    _patientPage(AppRoutes.consultations, 2, (_, _) => const ConsultationsPage()),
    _patientPage(AppRoutes.prescriptions, 3, (_, _) => const PrescriptionsPage()),
    _patientPage(AppRoutes.prescriptionReader, 3, (_, _) => const PrescriptionReaderPage()),
    _patientPage('/medicines', 9, (_, state) => MedicineSearchPage(
          key: ValueKey('medicines-${state.uri.queryParameters['q']}'),
          initialQuery: state.uri.queryParameters['q'] ?? '',
        )),
    _patientDetail('/medicines/product/:id', 9, 'Medicine', '/medicines',
        (_, state) => MedicineDetailPage(brandId: _routeId(state))),
    _patientDetail('/medicines/generic/:id', 9, 'Generic', '/medicines',
        (_, state) => GenericDetailPage(genericId: _routeId(state))),
    _patientPage(AppRoutes.trends, 4, (_, state) => PatientDataPage(
      mode: 'results',
      reportId: int.tryParse(state.uri.queryParameters['report'] ?? ''),
    )),
    _patientDetail('/trends/test', 4, 'Test', AppRoutes.trends, (_, state) => TestDetailPage(
          key: ValueKey('test-${state.uri.queryParameters['name']}-${state.uri.queryParameters['unit']}'),
          testName: state.uri.queryParameters['name'] ?? '',
          unit: state.uri.queryParameters['unit'] ?? '',
        )),
    _patientPage(AppRoutes.history, 5, (_, _) => const PatientDataPage(mode: 'history')),
    _patientPage(AppRoutes.sharing, 6, (_, state) => SharingPage(
      specialty: state.uri.queryParameters['specialty'],
    )),
    _patientPage(AppRoutes.profile, 7, (_, _) => const PatientDataPage(mode: 'profile')),
    _patientPage(AppRoutes.notifications, 8, (_, _) => const NotificationsPage()),

    // Doctor
    GoRoute(
      path: AppRoutes.doctorPending,
      builder: (context, state) => const TermsGate(child: DoctorPendingPage()),
    ),
    _doctorPage(AppRoutes.doctorHome, 0, (_, _) => const DoctorPatientsPage()),
    _doctorPage(AppRoutes.doctorReferrals, 1, (_, _) => const DoctorReferralsPage()),
    _doctorPage(AppRoutes.doctorProfile, 2, (_, _) => const DoctorProfilePage()),
    _doctorPage(AppRoutes.doctorNotifications, 3, (_, _) => const NotificationsPage(doctor: true)),
    _doctorPage(
      AppRoutes.doctorPrescriptionReader,
      4,
      (_, _) => const PrescriptionReaderPage(doctor: true),
    ),
    _doctorPage('/doctor/medicines', 5, (_, state) => MedicineSearchPage(
          key: ValueKey('doctor-medicines-${state.uri.queryParameters['q']}'),
          doctor: true,
          initialQuery: state.uri.queryParameters['q'] ?? '',
        )),
    _doctorPage(
      '/doctor/medicines/product/:id',
      5,
      (_, state) => MedicineDetailPage(brandId: _routeId(state), doctor: true),
      title: 'Medicine',
      back: (_) => '/doctor/medicines',
    ),
    _doctorPage(
      '/doctor/medicines/generic/:id',
      5,
      (_, state) => GenericDetailPage(genericId: _routeId(state), doctor: true),
      title: 'Generic',
      back: (_) => '/doctor/medicines',
    ),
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
    _doctorPage(
      '/doctor/patients/:id/reports',
      0,
      (_, state) => DoctorReportsPage(
        key: ValueKey('reports-${_patientId(state)}'),
        patientId: _patientId(state),
      ),
      title: 'Medical reports',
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
    _adminPage(AppRoutes.adminAdmins, 4, (_, _) => const AdminAdminsPage()),
    _adminPage(AppRoutes.adminAccount, 5, (_, _) => const AdminAccountPage()),
  ],
);
