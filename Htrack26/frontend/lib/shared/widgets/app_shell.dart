import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';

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
