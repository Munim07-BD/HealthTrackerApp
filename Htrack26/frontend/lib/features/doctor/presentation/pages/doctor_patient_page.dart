import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/access_hours_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

Future<List<Map<String, dynamic>>> searchColleagues(
  String query,
  String? specialty,
) async {
  final response = await ApiService.doctorRequest(
    'colleagues',
    query: {'q': query, 'specialty': specialty ?? ''},
  );
  return mapList(response['doctors']);
}

/// Screen 24: one patient's shared tests, access window and care team.
class DoctorPatientPage extends StatefulWidget {
  final int patientId;

  const DoctorPatientPage({super.key, required this.patientId});

  @override
  State<DoctorPatientPage> createState() => _DoctorPatientPageState();
}

class _DoctorPatientPageState extends State<DoctorPatientPage> {
  late Future<Map<String, dynamic>> _overview;

  @override
  void initState() {
    super.initState();
    _overview = _load();
  }

  Future<Map<String, dynamic>> _load() =>
      ApiService.doctorRequest('patients/${widget.patientId}');

  void _reload() => setState(() => _overview = _load());

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _overview,
      onRetry: _reload,
      builder: (context, data) {
        final patient = Map<String, dynamic>.from(data['patient'] as Map);
        final access = Map<String, dynamic>.from(data['access'] as Map);
        final tests = mapList(data['tests']);
        final team = mapList(data['care_team']);
        final shared = (access['test_names'] as List).join(', ');
        final hours = AccessHours.from(data['prescription_access']);
        final reportHours = AccessHours.from(data['report_access']);

        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Row(
              children: [
                InitialsAvatar(patient['full_name'], radius: 26),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '${patient['full_name']}',
                        style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
                      ),
                      Text(
                        '${patient['patient_code'] ?? ''}'
                        '${patient['date_of_birth'] != null ? ' · Born ${Fmt.date(patient['date_of_birth'])}' : ''}',
                        style: TextStyle(color: Colors.grey.shade700),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            Card(
              color: Colors.teal.withValues(alpha: 0.07),
              elevation: 0,
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Shared with you: $shared'),
                    const SizedBox(height: 4),
                    Text(
                      'Access ${Fmt.endsIn(access['expires_at'])} · ${Fmt.date(access['expires_at'])}',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ],
                ),
              ),
            ),
            const SectionLabel('Shared tests'),
            for (final test in tests) _TestTile(widget.patientId, test),
            const SectionLabel('Prescriptions'),
            Card(
              color: Colors.white,
              elevation: 0,
              margin: EdgeInsets.zero,
              child: ListTile(
                leading: Icon(
                  hours.openNow ? Icons.receipt_long_outlined : Icons.lock_clock_outlined,
                  color: hours.openNow ? Colors.teal : Colors.blueGrey,
                ),
                title: const Text('Saved prescriptions', style: TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text(
                  '${hours.stateLabel} · ${hours.nextChange}\n'
                  'Your hours: ${hours.summary}',
                ),
                isThreeLine: true,
                trailing: StatusChip.auto(hours.stateLabel),
                onTap: () => context.go('/doctor/patients/${widget.patientId}/prescriptions'),
              ),
            ),
            const SectionLabel('Medical reports'),
            Card(
              color: Colors.white,
              elevation: 0,
              margin: EdgeInsets.zero,
              child: ListTile(
                leading: Icon(
                  reportHours.openNow ? Icons.description_outlined : Icons.lock_clock_outlined,
                  color: reportHours.openNow ? Colors.teal : Colors.blueGrey,
                ),
                title: const Text('Uploaded reports', style: TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text(
                  '${reportHours.stateLabel} · ${reportHours.nextChange}\n'
                  'Your hours: ${reportHours.summary}',
                ),
                isThreeLine: true,
                trailing: StatusChip.auto(reportHours.stateLabel),
                onTap: () => context.go('/doctor/patients/${widget.patientId}/reports'),
              ),
            ),
            const SizedBox(height: 6),
            const HintText(
              'You can open prescriptions and reports only if an admin gave you that access, '
              'and only inside the hours they set.',
              icon: Icons.schedule_outlined,
            ),
            const SectionLabel('Care team'),
            if (team.isEmpty)
              const HintText('You are the only doctor on this case.')
            else
              for (final doctor in team)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: InitialsAvatar(doctor['full_name']),
                  title: Text(Fmt.doctorName(doctor)),
                  subtitle: Text('${doctor['specialty']} · Verified'),
                ),
            const SizedBox(height: 16),
            Wrap(
              spacing: 12,
              runSpacing: 10,
              children: [
                OutlinedButton.icon(
                  onPressed: () => _addColleague(patient),
                  icon: const Icon(Icons.group_add_outlined),
                  label: const Text('Add a colleague'),
                ),
                FilledButton.icon(
                  onPressed: () => _refer(patient),
                  icon: const Icon(Icons.forward_to_inbox_outlined),
                  label: const Text('Refer patient'),
                ),
              ],
            ),
            const SizedBox(height: 20),
            const HintText(
              "This view was recorded in the patient's access log.",
              icon: Icons.visibility_outlined,
            ),
          ],
        );
      },
    );
  }

  // Screen 26
  Future<void> _addColleague(Map<String, dynamic> patient) async {
    final colleague = await pickDoctor(
      context,
      search: searchColleagues,
      title: 'Add a colleague',
      message: 'Bring another verified doctor into the case for ${patient['full_name']}.',
    );
    if (colleague == null || !mounted) return;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Add ${Fmt.doctorName(colleague)}?'),
        content: const Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SectionLabel('What happens'),
            HintText('The patient sees this in their Doctor Access page and access log, '
                'and can end it at any time.'),
            SizedBox(height: 8),
            HintText('They see the same tests you see, and no more.'),
            SizedBox(height: 8),
            HintText("Their access ends when the patient's grant to you ends."),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Add to case')),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    try {
      await ApiService.doctorRequest(
        'patients/${widget.patientId}/colleagues',
        method: 'POST',
        body: {'doctor_id': colleague['id']},
      );
      if (!mounted) return;
      showSnack(context, '${Fmt.doctorName(colleague)} was added to the case.');
      _reload();
    } catch (e) {
      if (mounted) showSnack(context, Fmt.errorText(e), isError: true);
    }
  }

  // Screen 27
  Future<void> _refer(Map<String, dynamic> patient) async {
    List<String> specialties = [];
    try {
      specialties = await ApiService.getSpecialties();
    } catch (_) {}
    if (!mounted) return;

    final sent = await showDialog<bool>(
      context: context,
      builder: (_) => _ReferDialog(
        patientId: widget.patientId,
        patientName: '${patient['full_name']}',
        specialties: specialties,
      ),
    );
    if (sent == true && mounted) {
      showSnack(context, 'Referral sent. The patient must approve it first.');
    }
  }
}

class _TestTile extends StatelessWidget {
  final int patientId;
  final Map<String, dynamic> test;

  const _TestTile(this.patientId, this.test);

  @override
  Widget build(BuildContext context) {
    final latest = test['latest'] is Map ? test['latest'] as Map : null;
    final name = '${test['test_name']}';
    final trend = '${test['trend']}';
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        title: Text(name, style: const TextStyle(fontWeight: FontWeight.w600)),
        subtitle: Text(
          latest == null
              ? 'No results yet'
              : '${Fmt.value(latest['value'], latest['unit'])} · ${Fmt.date(latest['test_date'])}'
                  ' · ${test['count']} results',
        ),
        trailing: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            StatusChip.auto(trend),
            const Icon(Icons.chevron_right),
          ],
        ),
        onTap: () => context.go(
          Uri(
            path: '/doctor/patients/$patientId/test',
            queryParameters: {'name': name},
          ).toString(),
        ),
      ),
    );
  }
}

class _ReferDialog extends StatefulWidget {
  final int patientId;
  final String patientName;
  final List<String> specialties;

  const _ReferDialog({
    required this.patientId,
    required this.patientName,
    required this.specialties,
  });

  @override
  State<_ReferDialog> createState() => _ReferDialogState();
}

class _ReferDialogState extends State<_ReferDialog> {
  final _reason = TextEditingController();
  String? _specialty;
  Map<String, dynamic>? _doctor;
  bool _sending = false;
  String? _error;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _chooseDoctor() async {
    final doctor = await pickDoctor(
      context,
      search: searchColleagues,
      title: 'Choose a doctor',
      specialties: widget.specialties,
      initialSpecialty: _specialty,
    );
    if (doctor != null) {
      setState(() {
        _doctor = doctor;
        _specialty = '${doctor['specialty']}';
      });
    }
  }

  Future<void> _send() async {
    if (_doctor == null) {
      setState(() => _error = 'Choose a doctor to refer to.');
      return;
    }
    if (_reason.text.trim().length < 3) {
      setState(() => _error = 'Add a short reason for the referral.');
      return;
    }
    setState(() {
      _sending = true;
      _error = null;
    });
    try {
      await ApiService.doctorRequest(
        'patients/${widget.patientId}/referrals',
        method: 'POST',
        body: {'doctor_id': _doctor!['id'], 'reason': _reason.text.trim()},
      );
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      setState(() {
        _sending = false;
        _error = Fmt.errorText(e);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Refer patient'),
      content: SizedBox(
        width: 420,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              HintText(
                '${widget.patientName} must approve before anything is shared with the new doctor.',
              ),
              const SizedBox(height: 16),
              if (widget.specialties.isNotEmpty) ...[
                DropdownButtonFormField<String?>(
                  initialValue: _specialty,
                  isExpanded: true,
                  decoration: const InputDecoration(
                    labelText: 'Specialty',
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    const DropdownMenuItem<String?>(value: null, child: Text('Any specialty')),
                    for (final s in widget.specialties)
                      DropdownMenuItem<String?>(value: s, child: Text(s)),
                  ],
                  onChanged: _sending
                      ? null
                      : (value) => setState(() {
                            _specialty = value;
                            if (_doctor != null && value != null && _doctor!['specialty'] != value) {
                              _doctor = null;
                            }
                          }),
                ),
                const SizedBox(height: 12),
              ],
              OutlinedButton(
                onPressed: _sending ? null : _chooseDoctor,
                style: OutlinedButton.styleFrom(
                  padding: const EdgeInsets.all(12),
                  alignment: Alignment.centerLeft,
                ),
                child: _doctor == null
                    ? const Text('Choose a doctor')
                    : Row(
                        children: [
                          InitialsAvatar(_doctor!['full_name'], radius: 16),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              '${Fmt.doctorName(_doctor)}\n${_doctor!['specialty']} · Verified',
                            ),
                          ),
                          const Icon(Icons.check_circle, color: Colors.teal),
                        ],
                      ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _reason,
                enabled: !_sending,
                maxLines: 3,
                maxLength: 1000,
                decoration: const InputDecoration(
                  labelText: 'Reason for referral',
                  border: OutlineInputBorder(),
                ),
              ),
              if (_error != null)
                Text(_error!, style: TextStyle(color: Colors.red.shade700)),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _sending ? null : () => Navigator.pop(context, false),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: _sending ? null : _send,
          child: _sending
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                )
              : const Text('Send for patient approval'),
        ),
      ],
    );
  }
}
