import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';

import 'auth_page.dart';
import 'consultations_page.dart';
import 'prescriptions_page.dart';
import 'reports_page.dart';
import 'patient_features.dart';
import 'services/api_service.dart';

void main() {
  runApp(const Htrack26App());
}

final GoRouter _router = GoRouter(
  initialLocation: '/login',
  redirect: (context, state) async {
    final public = state.uri.path == '/login' || state.uri.path == '/register';
    if (!public && await ApiService.getAccessToken() == null) return '/login';
    return null;
  },
  routes: [
    GoRoute(path: '/login', builder: (context, state) => const AuthPage()),
    GoRoute(path: '/register', builder: (context, state) => const AuthPage()),
    GoRoute(
      path: '/',
      builder: (context, state) =>
          const HtrackShell(selectedIndex: 0, child: DashboardPage()),
    ),
    GoRoute(
      path: '/reports',
      builder: (context, state) =>
          const HtrackShell(selectedIndex: 1, child: ReportsPage()),
    ),
    GoRoute(
      path: '/consultations',
      builder: (context, state) =>
          const HtrackShell(selectedIndex: 2, child: ConsultationsPage()),
    ),
    GoRoute(
      path: '/prescriptions',
      builder: (context, state) =>
          const HtrackShell(selectedIndex: 3, child: PrescriptionsPage()),
    ),
    GoRoute(
      path: '/trends',
      builder: (context, state) => const HtrackShell(
        selectedIndex: 4,
        child: PatientDataPage(mode: 'results'),
      ),
    ),
    GoRoute(
      path: '/history',
      builder: (context, state) => const HtrackShell(
        selectedIndex: 5,
        child: PatientDataPage(mode: 'history'),
      ),
    ),
    GoRoute(
      path: '/profile',
      builder: (context, state) => const HtrackShell(
        selectedIndex: 6,
        child: PatientDataPage(mode: 'profile'),
      ),
    ),
  ],
);

class Htrack26App extends StatelessWidget {
  const Htrack26App({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'Htrack26',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.teal),
        scaffoldBackgroundColor: const Color(0xFFF7FAFA),
      ),
      routerConfig: _router,
    );
  }
}

class HtrackShell extends StatelessWidget {
  final int selectedIndex;
  final Widget child;

  const HtrackShell({
    super.key,
    required this.selectedIndex,
    required this.child,
  });

  static const List<String> _titles = [
    'Dashboard',
    'Medical Reports',
    'Consultations',
    'Prescriptions',
    'Health Trends',
    'Medical History',
    'My Profile',
  ];

  static const List<IconData> _icons = [
    Icons.dashboard_outlined,
    Icons.folder_open_outlined,
    Icons.medical_services_outlined,
    Icons.receipt_long_outlined,
    Icons.show_chart,
    Icons.history,
    Icons.person_outline,
  ];

  static const List<String> _routes = [
    '/',
    '/reports',
    '/consultations',
    '/prescriptions',
    '/trends',
    '/history',
    '/profile',
  ];

  void _navigate(BuildContext context, int index) {
    context.go(_routes[index]);
  }

  Widget _buildNavigation(BuildContext context, {required bool drawerMode}) {
    return ListView(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 12),
      children: [
        if (drawerMode)
          const Padding(
            padding: EdgeInsets.fromLTRB(12, 12, 12, 24),
            child: Text(
              'Htrack26',
              style: TextStyle(
                fontSize: 25,
                fontWeight: FontWeight.bold,
                color: Colors.teal,
              ),
            ),
          ),
        for (int i = 0; i < _titles.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 5),
            child: ListTile(
              selected: selectedIndex == i,
              selectedTileColor: Colors.teal.withValues(alpha: 0.12),
              selectedColor: Colors.teal,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(10),
              ),
              leading: Icon(_icons[i]),
              title: Text(_titles[i]),
              onTap: () {
                if (drawerMode) {
                  Navigator.of(context).pop();
                }
                _navigate(context, i);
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
            title: Text(_titles[selectedIndex]),
            actions: [IconButton(tooltip: 'Logout', icon: const Icon(Icons.logout), onPressed: () async {
              try { await ApiService.logout(); if (context.mounted) context.go('/login'); }
              catch (e) { if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
            })],
            backgroundColor: Colors.white,
            surfaceTintColor: Colors.white,
            elevation: 0,
            leading: isDesktop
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
                'Project done by Avishek Mallick | 2131534',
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
                        const Padding(
                          padding: EdgeInsets.all(22),
                          child: Text(
                            'Htrack26',
                            style: TextStyle(
                              fontSize: 26,
                              fontWeight: FontWeight.bold,
                              color: Colors.teal,
                            ),
                          ),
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

class DashboardPage extends StatelessWidget {
  const DashboardPage({super.key});

  static const List<_DashboardItem> _items = [
    _DashboardItem(
      title: 'Medical Reports',
      description: 'Upload and manage your medical reports.',
      icon: Icons.folder_open_outlined,
      route: '/reports',
    ),
    _DashboardItem(
      title: 'Consultations',
      description: 'Manage medical consultations.',
      icon: Icons.medical_services_outlined,
      route: '/consultations',
    ),
    _DashboardItem(
      title: 'Prescriptions',
      description: 'View your prescriptions.',
      icon: Icons.receipt_long_outlined,
      route: '/prescriptions',
    ),
    _DashboardItem(
      title: 'Health Trends',
      description: 'Explore your health trends.',
      icon: Icons.show_chart,
      route: '/trends',
    ),
    _DashboardItem(
      title: 'Medical History',
      description: 'View your medical history.',
      icon: Icons.history,
      route: '/history',
    ),
    _DashboardItem(
      title: 'My Profile',
      description: 'Manage your profile.',
      icon: Icons.person_outline,
      route: '/profile',
    ),
  ];

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      padding: const EdgeInsets.all(22),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(24),
            decoration: BoxDecoration(
              color: Colors.teal,
              borderRadius: BorderRadius.circular(16),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                FutureBuilder<Map<String, dynamic>?>(future: ApiService.getSavedPatient(), builder: (context, snapshot) => Text(
                  'Welcome, ${snapshot.data?["full_name"] ?? "patient"}',
                  style: TextStyle(
                    color: Colors.white,
                    fontSize: 25,
                    fontWeight: FontWeight.bold,
                  ),
                )),
                SizedBox(height: 10),
                Text(
                  'Your healthcare tracking platform.',
                  style: TextStyle(color: Colors.white, fontSize: 15),
                ),
              ],
            ),
          ),
          const SizedBox(height: 28),
          const Text(
            'Our Services',
            style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 16),
          LayoutBuilder(
            builder: (context, constraints) {
              final columns = constraints.maxWidth >= 1000
                  ? 3
                  : constraints.maxWidth >= 600
                  ? 2
                  : 1;

              return GridView.builder(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                itemCount: _items.length,
                gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                  crossAxisCount: columns,
                  crossAxisSpacing: 16,
                  mainAxisSpacing: 16,
                  mainAxisExtent: 155,
                ),
                itemBuilder: (context, index) {
                  final item = _items[index];

                  return Card(
                    elevation: 1,
                    color: Colors.white,
                    child: InkWell(
                      borderRadius: BorderRadius.circular(12),
                      onTap: () => context.go(item.route),
                      child: Padding(
                        padding: const EdgeInsets.all(18),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(item.icon, color: Colors.teal, size: 32),
                            const SizedBox(height: 12),
                            Text(
                              item.title,
                              style: const TextStyle(
                                fontWeight: FontWeight.bold,
                                fontSize: 17,
                              ),
                            ),
                            const SizedBox(height: 6),
                            Text(
                              item.description,
                              style: TextStyle(
                                color: Colors.grey.shade700,
                                fontSize: 13,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  );
                },
              );
            },
          ),
        ],
      ),
    );
  }
}

class _DashboardItem {
  final String title;
  final String description;
  final IconData icon;
  final String route;

  const _DashboardItem({
    required this.title,
    required this.description,
    required this.icon,
    required this.route,
  });
}

class ServicePage extends StatelessWidget {
  final String title;
  final String description;
  final IconData icon;

  const ServicePage({
    super.key,
    required this.title,
    required this.description,
    required this.icon,
  });

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 65, color: Colors.teal),
            const SizedBox(height: 18),
            Text(
              title,
              style: const TextStyle(fontSize: 25, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 10),
            Text(
              description,
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 15, color: Colors.grey.shade700),
            ),
            const SizedBox(height: 22),
            ElevatedButton.icon(
              onPressed: () => context.go('/'),
              icon: const Icon(Icons.arrow_back),
              label: const Text('Back to Dashboard'),
            ),
          ],
        ),
      ),
    );
  }
}
