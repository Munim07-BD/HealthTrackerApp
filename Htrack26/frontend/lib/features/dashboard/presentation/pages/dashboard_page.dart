import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';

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
      title: 'Doctor Access',
      description: 'Share results with doctors and see who viewed them.',
      icon: Icons.share_outlined,
      route: '/sharing',
    ),
    _DashboardItem(
      title: 'My Profile',
      description: 'Manage your profile.',
      icon: Icons.person_outline,
      route: '/profile',
    ),
    _DashboardItem(
      title: 'Notifications',
      description: 'Trend alerts and updates from your doctors.',
      icon: Icons.notifications_outlined,
      route: '/notifications',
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
                  // Taller tiles when the phone's font size setting is larger.
                  mainAxisExtent:
                      100 + 55 * MediaQuery.textScalerOf(context).scale(16) / 16,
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
                            Flexible(
                              child: Text(
                                item.description,
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  color: Colors.grey.shade700,
                                  fontSize: 13,
                                ),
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
