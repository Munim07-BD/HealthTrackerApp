import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/features/admin/presentation/widgets/admin_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// Everything admins have changed, newest first.
class AdminActivityPage extends StatefulWidget {
  const AdminActivityPage({super.key});

  @override
  State<AdminActivityPage> createState() => _AdminActivityPageState();
}

class _AdminActivityPageState extends State<AdminActivityPage> {
  String _target = '';
  int _reloads = 0;

  Future<Map<String, dynamic>> _load(int offset) => ApiService.adminRequest(
        'activity',
        query: {'target': _target, 'limit': '30', 'offset': '$offset'},
      );

  String? _linkFor(Map<String, dynamic> entry) {
    final id = entry['target_id'];
    return switch (entry['target_type']) {
      'doctor' when id != null => '/admin/doctors/$id',
      'patient' when id != null => '/admin/patients/$id',
      'admin' => '/admin/admins',
      'settings' => '/admin/prescription-access',
      _ => null,
    };
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => setState(() => _reloads++),
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          const HintText(
            'A permanent record of admin actions: approvals, suspensions, access hours and account changes. '
            'Entries cannot be edited or deleted.',
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final (value, label) in const [
                ('', 'Everything'),
                ('doctor', 'Doctors'),
                ('patient', 'Patients'),
                ('settings', 'Default hours'),
                ('admin', 'Admins'),
              ])
                ChoiceChip(
                  label: Text(label),
                  selected: _target == value,
                  onSelected: (_) => setState(() => _target = value),
                ),
            ],
          ),
          const SizedBox(height: 12),
          PagedColumn(
            key: ValueKey('$_target|$_reloads'),
            load: _load,
            itemsKey: 'entries',
            totalKey: 'total_entries',
            itemBuilder: (context, entry) {
              final link = _linkFor(entry);
              return Card(
                color: Colors.white,
                elevation: 0,
                margin: const EdgeInsets.only(bottom: 6),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 8),
                  child: ActivityTile(entry, onTap: link == null ? null : () => context.go(link)),
                ),
              );
            },
            empty: const EmptyCard(
              icon: Icons.history,
              title: 'Nothing yet',
              message: 'Admin actions will be listed here.',
            ),
          ),
        ],
      ),
    );
  }
}
