import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';

class ShellDestination {
  final String title;
  final IconData icon;
  final String route;

  const ShellDestination(this.title, this.icon, this.route);
}

const List<ShellDestination> patientDestinations = [
  ShellDestination('Dashboard', Icons.dashboard_outlined, '/'),
  ShellDestination('Medical Reports', Icons.folder_open_outlined, '/reports'),
  ShellDestination('Consultations', Icons.medical_services_outlined, '/consultations'),
  ShellDestination('Prescriptions', Icons.receipt_long_outlined, '/prescriptions'),
  ShellDestination('Health Trends', Icons.show_chart, '/trends'),
  ShellDestination('Medical History', Icons.history, '/history'),
  ShellDestination('Doctor Access', Icons.share_outlined, '/sharing'),
  ShellDestination('My Profile', Icons.person_outline, '/profile'),
];

const List<ShellDestination> doctorDestinations = [
  ShellDestination('Patients', Icons.people_alt_outlined, '/doctor'),
  ShellDestination('Referrals', Icons.forward_to_inbox_outlined, '/doctor/referrals'),
  ShellDestination('Profile', Icons.badge_outlined, '/doctor/profile'),
];

const List<ShellDestination> adminDestinations = [
  ShellDestination('Dashboard', Icons.space_dashboard_outlined, '/admin'),
  ShellDestination('Doctors', Icons.medical_services_outlined, '/admin/doctors'),
  ShellDestination('Prescription Access', Icons.schedule_outlined, '/admin/prescription-access'),
  ShellDestination('Patients', Icons.people_alt_outlined, '/admin/patients'),
  ShellDestination('Activity Log', Icons.history_outlined, '/admin/activity'),
  ShellDestination('Admins', Icons.admin_panel_settings_outlined, '/admin/admins'),
  ShellDestination('My Account', Icons.manage_accounts_outlined, '/admin/account'),
];

class HtrackShell extends StatelessWidget {
  final int selectedIndex;
  final Widget child;
  final List<ShellDestination> destinations;

  /// Overrides the app bar title (e.g. on a detail page).
  final String? title;

  /// Shows a back arrow to [backRoute] instead of the menu button.
  final String? backRoute;

  const HtrackShell({
    super.key,
    required this.selectedIndex,
    required this.child,
    this.destinations = patientDestinations,
    this.title,
    this.backRoute,
  });

  String? get _portalLabel {
    if (identical(destinations, doctorDestinations)) return 'DOCTOR PORTAL';
    if (identical(destinations, adminDestinations)) return 'ADMIN PORTAL';
    return null;
  }

  Future<void> _logout(BuildContext context) async {
    try {
      await ApiService.logout();
    } catch (_) {
      // The local session is cleared either way.
    }
    if (context.mounted) context.go('/login');
  }

  Widget _brand({double size = 25}) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Htrack26',
            style: TextStyle(
              fontSize: size,
              fontWeight: FontWeight.bold,
              color: Colors.teal,
            ),
          ),
          if (_portalLabel != null)
            Text(
              _portalLabel!,
              style: const TextStyle(
                fontSize: 11,
                letterSpacing: 1.4,
                fontWeight: FontWeight.w600,
                color: Colors.grey,
              ),
            ),
        ],
      );

  Widget _buildNavigation(BuildContext context, {required bool drawerMode}) {
    return ListView(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 12),
      children: [
        if (drawerMode)
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 12, 12, 24),
            child: _brand(),
          ),
        for (int i = 0; i < destinations.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 5),
            child: ListTile(
              selected: selectedIndex == i,
              selectedTileColor: Colors.teal.withValues(alpha: 0.12),
              selectedColor: Colors.teal,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(10),
              ),
              leading: Icon(destinations[i].icon),
              title: Text(destinations[i].title),
              onTap: () {
                if (drawerMode) {
                  Navigator.of(context).pop();
                }
                context.go(destinations[i].route);
              },
            ),
          ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final isDesktop = constraints.maxWidth >= 900;

        return Scaffold(
          appBar: AppBar(
            title: Text(title ?? destinations[selectedIndex].title),
            actions: [
              IconButton(
                tooltip: 'Logout',
                icon: const Icon(Icons.logout),
                onPressed: () => _logout(context),
              ),
            ],
            backgroundColor: Colors.white,
            surfaceTintColor: Colors.white,
            elevation: 0,
            leading: backRoute != null
                ? IconButton(
                    tooltip: 'Back',
                    icon: const Icon(Icons.arrow_back),
                    onPressed: () => context.go(backRoute!),
                  )
                : isDesktop
                    ? null
                    : Builder(
                        builder: (context) => IconButton(
                          icon: const Icon(Icons.menu),
                          onPressed: () {
                            Scaffold.of(context).openDrawer();
                          },
                        ),
                      ),
          ),
          drawer: isDesktop
              ? null
              : Drawer(
                  child: SafeArea(
                    child: _buildNavigation(context, drawerMode: true),
                  ),
                ),
          bottomNavigationBar: SafeArea(
            top: false,
            child: Container(
              color: Colors.white,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              child: const Text(
                'Project done by Avishek, Munim and Kabir',
                textAlign: TextAlign.center,
                style: TextStyle(fontSize: 12, color: Colors.grey),
              ),
            ),
          ),
          body: Row(
            children: [
              if (isDesktop)
                Container(
                  width: 250,
                  color: Colors.white,
                  child: SafeArea(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Padding(
                          padding: const EdgeInsets.all(22),
                          child: _brand(size: 26),
                        ),
                        Expanded(
                          child: _buildNavigation(context, drawerMode: false),
                        ),
                      ],
                    ),
                  ),
                ),
              if (isDesktop) const VerticalDivider(width: 1, thickness: 1),
              Expanded(child: child),
            ],
          ),
        );
      },
    );
  }
}
