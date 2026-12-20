import 'dart:async';

import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/features/admin/presentation/widgets/admin_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// Patient accounts: search, deactivate or reactivate, or delete them permanently.
/// Admins see account details only, never medical content.
class AdminPatientsPage extends StatefulWidget {
  const AdminPatientsPage({super.key});

  @override
  State<AdminPatientsPage> createState() => _AdminPatientsPageState();
}

class _AdminPatientsPageState extends State<AdminPatientsPage> {
  final _search = TextEditingController();
  Timer? _debounce;
  String _status = 'active';
  String _query = '';
  Map<String, dynamic> _counts = {};
  int _reloads = 0;

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<Map<String, dynamic>> _load(int offset) => ApiService.adminRequest(
        'patients',
        query: {'status': _status, 'q': _query, 'limit': '20', 'offset': '$offset'},
      );

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => setState(() => _reloads++),
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          const HintText(
            'Admins manage patient accounts only. Medical records stay private to the patient '
            'and the doctors they choose.',
            icon: Icons.lock_outline,
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            children: [
              for (final (value, label) in const [('active', 'Active'), ('inactive', 'Deactivated'), ('all', 'All')])
                ChoiceChip(
                  label: Text(_counts[value] == null ? label : '$label (${_counts[value]})'),
                  selected: _status == value,
                  onSelected: (_) => setState(() => _status = value),
                ),
            ],
          ),
          const SizedBox(height: 12),
          SearchField(
            controller: _search,
            hint: 'Search by name, Patient ID, email or phone',
            onChanged: (_) {
              _debounce?.cancel();
              _debounce = Timer(
                const Duration(milliseconds: 350),
                () => setState(() => _query = _search.text.trim()),
              );
            },
          ),
          const SizedBox(height: 12),
          PagedColumn(
            key: ValueKey('$_status|$_query|$_reloads'),
            load: _load,
            itemsKey: 'patients',
            totalKey: 'total_patients',
            onResponse: (response) {
              final counts = response['counts'];
              if (counts is Map) setState(() => _counts = Map<String, dynamic>.from(counts));
            },
            itemBuilder: (context, patient) => Card(
              color: Colors.white,
              elevation: 0,
              margin: const EdgeInsets.only(bottom: 10),
              child: ListTile(
                leading: InitialsAvatar(patient['full_name']),
                title: Text('${patient['full_name']}', style: const TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text(
                  '${patient['patient_code'] ?? '-'} · joined ${Fmt.date(patient['created_at'])}\n'
                  '${patient['email'] ?? patient['phone'] ?? 'No contact details'}',
                ),
                isThreeLine: true,
                trailing: StatusChip.auto(patient['is_active'] == true ? 'active' : 'inactive'),
                onTap: () => context.go('/admin/patients/${patient['id']}'),
              ),
            ),
            empty: EmptyCard(
              icon: Icons.people_outline,
              title: _query.isEmpty ? 'No patients here' : 'No matching patients',
              message: _query.isEmpty ? 'Patients appear here after they register.' : 'Try another name or Patient ID.',
            ),
          ),
        ],
      ),
    );
  }
}

/// One patient's account, record counts and who has access, with (de)activation.
class AdminPatientPage extends StatefulWidget {
  final int patientId;

  const AdminPatientPage({super.key, required this.patientId});

  @override
  State<AdminPatientPage> createState() => _AdminPatientPageState();
}

class _AdminPatientPageState extends State<AdminPatientPage> {
  late Future<Map<String, dynamic>> _data = _load();

  Future<Map<String, dynamic>> _load() => ApiService.adminRequest('patients/${widget.patientId}');

  void _reload() => setState(() => _data = _load());

  Future<void> _deactivate(Map<String, dynamic> patient) async {
    final confirmed = await confirmAction(
      context,
      title: 'Deactivate ${patient['full_name']}?',
      message: 'They are logged out and cannot log in. Doctors can no longer see their data. '
          'Nothing is deleted, and you can reactivate the account later.',
      confirmLabel: 'Deactivate',
      destructive: true,
    );
    if (!confirmed || !mounted) return;
    await runAdminAction(
      context,
      () => ApiService.adminRequest('patients/${widget.patientId}/deactivate', method: 'POST'),
      onDone: _reload,
    );
  }

  Future<void> _reactivate(Map<String, dynamic> patient) async {
    final confirmed = await confirmAction(
      context,
      title: 'Reactivate ${patient['full_name']}?',
      message: 'They can log in again with their Patient ID and password.',
      confirmLabel: 'Reactivate',
    );
    if (!confirmed || !mounted) return;
    await runAdminAction(
      context,
      () => ApiService.adminRequest('patients/${widget.patientId}/reactivate', method: 'POST'),
      onDone: _reload,
    );
  }

  Future<void> _delete(Map<String, dynamic> patient) async {
    final confirmed = await confirmPermanentDelete(
      context,
      title: 'Delete ${patient['full_name']}?',
      message: 'This permanently deletes the patient account and everything in it: '
          'reports and their files, test values, prescriptions, consultations, notifications '
          'and all sharing with doctors. To stop them temporarily, deactivate the account instead.',
    );
    if (!confirmed || !mounted) return;
    await runAdminAction(
      context,
      () => ApiService.adminRequest('patients/${widget.patientId}', method: 'DELETE'),
      onDone: () => context.go('/admin/patients'),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _data,
      onRetry: _reload,
      builder: (context, data) {
        final patient = Map<String, dynamic>.from(data['patient'] as Map);
        final counts = Map<String, dynamic>.from(data['record_counts'] as Map);
        final doctors = mapList(data['doctors_with_access']);
        final active = patient['is_active'] == true;

        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Row(
              children: [
                InitialsAvatar(patient['full_name'], radius: 28),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${patient['full_name']}',
                        style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
                      ),
                      Text('${patient['patient_code'] ?? ''}'),
                    ],
                  ),
                ),
                StatusChip.auto(active ? 'active' : 'inactive'),
              ],
            ),
            const SizedBox(height: 16),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                if (active)
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(foregroundColor: Colors.red.shade700),
                    onPressed: () => _deactivate(patient),
                    icon: const Icon(Icons.pause_circle_outline),
                    label: const Text('Deactivate account'),
                  )
                else
                  FilledButton.tonalIcon(
                    onPressed: () => _reactivate(patient),
                    icon: const Icon(Icons.play_circle_outline),
                    label: const Text('Reactivate account'),
                  ),
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(foregroundColor: Colors.red.shade700),
                  onPressed: () => _delete(patient),
                  icon: const Icon(Icons.delete_forever_outlined),
                  label: const Text('Delete account'),
                ),
              ],
            ),
            const SectionLabel('Account'),
            InfoCard({
              'Patient ID': patient['patient_code'],
              'Email': patient['email'],
              'Phone': patient['phone'],
              'Date of birth': patient['date_of_birth'] == null ? null : Fmt.date(patient['date_of_birth']),
              'Registered': Fmt.dateTime(patient['created_at']),
            }),
            const SectionLabel('Records (counts only)'),
            TileGrid(
              children: [
                StatTile(label: 'Prescriptions', value: counts['prescriptions'], icon: Icons.receipt_long_outlined),
                StatTile(
                  label: 'Medical reports',
                  value: counts['reports'],
                  icon: Icons.folder_open_outlined,
                  color: Colors.indigo,
                ),
                StatTile(
                  label: 'Consultations',
                  value: counts['consultations'],
                  icon: Icons.medical_services_outlined,
                  color: Colors.blueGrey,
                ),
                StatTile(
                  label: 'Test results',
                  value: counts['test_results'],
                  icon: Icons.show_chart,
                  color: Colors.deepPurple,
                ),
              ],
            ),
            const SectionLabel('Doctors with access now'),
            if (doctors.isEmpty)
              const HintText('This patient is not sharing data with any doctor.')
            else
              for (final doctor in doctors)
                Card(
                  color: Colors.white,
                  elevation: 0,
                  margin: const EdgeInsets.only(bottom: 8),
                  child: ListTile(
                    leading: InitialsAvatar(doctor['full_name']),
                    title: Text(Fmt.doctorName(doctor)),
                    subtitle: Text(
                      '${doctor['specialty']} · ${doctor['kind']} · ${doctor['test_count']} test(s) · '
                      '${Fmt.endsIn(doctor['expires_at'])}',
                    ),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () => context.go('/admin/doctors/${doctor['id']}'),
                  ),
                ),
          ],
        );
      },
    );
  }
}
