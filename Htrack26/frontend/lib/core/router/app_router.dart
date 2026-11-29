import 'package:go_router/go_router.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/features/auth/presentation/pages/auth_page.dart';
import 'package:htrack26/features/consultations/presentation/pages/consultations_page.dart';
import 'package:htrack26/features/dashboard/presentation/pages/dashboard_page.dart';
import 'package:htrack26/features/patient/presentation/pages/patient_data_page.dart';
import 'package:htrack26/features/prescriptions/presentation/pages/prescriptions_page.dart';
import 'package:htrack26/features/reports/presentation/pages/reports_page.dart';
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
  static const String profile = '/profile';
}

final GoRouter appRouter = GoRouter(
  initialLocation: AppRoutes.login,
  redirect: (context, state) async {
    final public = state.uri.path == AppRoutes.login ||
        state.uri.path == AppRoutes.register;
    if (!public && await ApiService.getAccessToken() == null) {
      return AppRoutes.login;
    }
    return null;
  },
  routes: [
    GoRoute(
      path: AppRoutes.login,
      builder: (context, state) => const AuthPage(),
    ),
    GoRoute(
      path: AppRoutes.register,
      builder: (context, state) => const AuthPage(),
    ),
    GoRoute(
      path: AppRoutes.dashboard,
      builder: (context, state) =>
          const HtrackShell(selectedIndex: 0, child: DashboardPage()),
    ),
    GoRoute(
      path: AppRoutes.reports,
      builder: (context, state) =>
          const HtrackShell(selectedIndex: 1, child: ReportsPage()),
    ),
    GoRoute(
      path: AppRoutes.consultations,
      builder: (context, state) =>
          const HtrackShell(selectedIndex: 2, child: ConsultationsPage()),
    ),
    GoRoute(
      path: AppRoutes.prescriptions,
      builder: (context, state) =>
          const HtrackShell(selectedIndex: 3, child: PrescriptionsPage()),
    ),
    GoRoute(
      path: AppRoutes.trends,
      builder: (context, state) => const HtrackShell(
        selectedIndex: 4,
        child: PatientDataPage(mode: 'results'),
      ),
    ),
    GoRoute(
      path: AppRoutes.history,
      builder: (context, state) => const HtrackShell(
        selectedIndex: 5,
        child: PatientDataPage(mode: 'history'),
      ),
    ),
    GoRoute(
      path: AppRoutes.profile,
      builder: (context, state) => const HtrackShell(
        selectedIndex: 6,
        child: PatientDataPage(mode: 'profile'),
      ),
    ),
  ],
);
