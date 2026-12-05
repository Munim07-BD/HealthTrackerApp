import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/features/admin/presentation/widgets/admin_widgets.dart';
import 'package:htrack26/shared/widgets/access_hours_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// Admin home: what needs attention, key numbers and recent admin activity.
class AdminDashboardPage extends StatefulWidget {
  const AdminDashboardPage({super.key});

  @override
  State<AdminDashboardPage> createState() => _AdminDashboardPageState();
}

class _AdminDashboardPageState extends State<AdminDashboardPage> {
  late Future<Map<String, dynamic>> _data = _load();

  Future<Map<String, dynamic>> _load() => ApiService.adminRequest('dashboard');

  void _reload() => setState(() => _data = _load());

  Future<void> _approve(Map<String, dynamic> doctor) async {
    final note = await askNote(
      context,
      title: 'Approve ${Fmt.doctorName(doctor)}?',
      message: 'Check licence ${doctor['licence_number']} before approving. Once approved, '
          'patients can find this doctor and share data with them.',
      confirmLabel: 'Approve',
    );
    if (note == null || !mounted) return;
    await runAdminAction(
      context,
      () => ApiService.adminRequest(
        'doctors/${doctor['id']}/approve',
        method: 'POST',
        body: {'note': note},
      ),
      onDone: _reload,
    );
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _data,
      onRetry: _reload,
      builder: (context, data) {
        final doctors = Map<String, dynamic>.from(data['doctors'] as Map);
        final patients = Map<String, dynamic>.from(data['patients'] as Map);
        final records = Map<String, dynamic>.from(data['records'] as Map);
        final access = Map<String, dynamic>.from(data['prescription_access'] as Map);
        final defaultHours = AccessHours.from(access['default']);
        final pending = mapList(data['pending_doctors']);
        final activity = mapList(data['recent_activity']);

        return RefreshIndicator(
          onRefresh: () async {
            _reload();
            await _data.catchError((_) => <String, dynamic>{});
          },
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              _Welcome(pendingCount: (doctors['pending'] as num?)?.toInt() ?? 0),
              if ((data['pending_admins'] as num? ?? 0) > 0)
                Card(
                  child: ListTile(
                    leading: const Icon(Icons.notifications_active_outlined),
                    title: const Text('Admin registrations awaiting approval'),
                    subtitle: Text('${data['pending_admins']} pending'),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () => context.go('/admin/admins'),
                  ),
                ),
              const SectionLabel('Overview'),
              TileGrid(
                children: [
                  StatTile(
                    label: 'Doctors waiting for approval',
                    value: doctors['pending'],
                    icon: Icons.pending_actions_outlined,
                    color: Colors.amber.shade800,
                    onTap: () => context.go('/admin/doctors?status=pending'),
                  ),
                  StatTile(
                    label: 'Approved doctors',
                    value: doctors['approved'],
                    icon: Icons.verified_outlined,
                    onTap: () => context.go('/admin/doctors?status=approved'),
                  ),
                  StatTile(
                    label: 'Suspended doctors (${doctors['rejected']} rejected)',
                    value: doctors['suspended'],
                    icon: Icons.block_outlined,
                    color: Colors.red.shade700,
                    onTap: () => context.go('/admin/doctors?status=suspended'),
                  ),
                  StatTile(
                    label: 'Active patients (${patients['inactive']} deactivated)',
                    value: patients['active'],
                    icon: Icons.people_alt_outlined,
                    color: Colors.indigo,
                    onTap: () => context.go('/admin/patients'),
                  ),
                  StatTile(
                    label: 'Saved prescriptions',
                    value: records['prescriptions'],
                    icon: Icons.receipt_long_outlined,
                    color: Colors.deepPurple,
                  ),
                  StatTile(
                    label: 'Active patient-to-doctor shares',
                    value: data['active_grants'],
                    icon: Icons.share_outlined,
                    color: Colors.blueGrey,
                  ),
                ],
              ),
              const SectionLabel('Prescription access'),
              Card(
                color: Colors.white,
                elevation: 0,
                margin: EdgeInsets.zero,
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${access['doctors_open_now']} of ${access['approved_doctors']} approved doctors '
                        'can open prescriptions right now',
                        style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        defaultHours.hasHours
                            ? 'Default hours: ${defaultHours.summary}'
                            : 'No default hours set: only doctors with their own hours can open prescriptions.',
                        style: TextStyle(color: Colors.grey.shade800),
                      ),
                      Text(
                        '${access['custom_schedules']} doctor(s) have their own hours.',
                        style: TextStyle(color: Colors.grey.shade700),
                      ),
                      const SizedBox(height: 12),
                      FilledButton.tonalIcon(
                        onPressed: () => context.go('/admin/prescription-access'),
                        icon: const Icon(Icons.schedule_outlined),
                        label: const Text('Manage access hours'),
                      ),
                    ],
                  ),
                ),
              ),
              SectionLabel('Waiting for approval (${doctors['pending']})'),
              if (pending.isEmpty)
                const HintText('No doctors are waiting. New doctor sign-ups appear here.')
              else
                for (final doctor in pending)
                  Card(
                    color: Colors.white,
                    elevation: 0,
                    margin: const EdgeInsets.only(bottom: 8),
                    child: ListTile(
                      leading: InitialsAvatar(doctor['full_name']),
                      title: Text(Fmt.doctorName(doctor)),
                      subtitle: Text(
                        '${doctor['specialty']} · licence ${doctor['licence_number']}\n'
                        'Registered ${Fmt.dateTime(doctor['created_at'])}',
                      ),
                      isThreeLine: true,
                      onTap: () => context.go('/admin/doctors/${doctor['id']}'),
                      trailing: Wrap(
                        spacing: 4,
                        children: [
                          IconButton(
                            tooltip: 'Approve',
                            color: Colors.teal,
                            icon: const Icon(Icons.check_circle_outline),
                            onPressed: () => _approve(doctor),
                          ),
                          IconButton(
                            tooltip: 'Review',
                            icon: const Icon(Icons.chevron_right),
                            onPressed: () => context.go('/admin/doctors/${doctor['id']}'),
                          ),
                        ],
                      ),
                    ),
                  ),
              if (((doctors['pending'] as num?) ?? 0) > pending.length)
                TextButton(
                  onPressed: () => context.go('/admin/doctors?status=pending'),
                  child: const Text('See all waiting doctors'),
                ),
              Row(
                children: [
                  const Expanded(child: SectionLabel('Recent admin activity')),
                  TextButton(
                    onPressed: () => context.go('/admin/activity'),
                    child: const Text('View all'),
                  ),
                ],
              ),
              ActivityCard(activity),
            ],
          ),
        );
      },
    );
  }
}

class _Welcome extends StatelessWidget {
  final int pendingCount;

  const _Welcome({required this.pendingCount});

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        color: Colors.teal,
        borderRadius: BorderRadius.circular(16),
      ),
      child: FutureBuilder<Map<String, dynamic>?>(
        future: ApiService.getSavedAdmin(),
        builder: (context, snapshot) => Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Welcome, ${snapshot.data?['full_name'] ?? 'Admin'}',
              style: const TextStyle(color: Colors.white, fontSize: 24, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            Text(
              pendingCount == 0
                  ? 'Everything is up to date.'
                  : '$pendingCount doctor${pendingCount == 1 ? ' is' : 's are'} waiting for licence verification.',
              style: const TextStyle(color: Colors.white, fontSize: 15),
            ),
          ],
        ),
      ),
    );
  }
}
