import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/features/admin/presentation/widgets/admin_widgets.dart';
import 'package:htrack26/features/admin/presentation/widgets/schedule_editor.dart';
import 'package:htrack26/shared/widgets/access_hours_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// One doctor: review their licence, approve/reject/suspend, and set when they
/// may open patients' prescriptions and medical reports.
class AdminDoctorPage extends StatefulWidget {
  final int doctorId;

  const AdminDoctorPage({super.key, required this.doctorId});

  @override
  State<AdminDoctorPage> createState() => _AdminDoctorPageState();
}

class _AdminDoctorPageState extends State<AdminDoctorPage> {
  late Future<(Map<String, dynamic>, TimezoneCatalog)> _data = _load();

  Future<(Map<String, dynamic>, TimezoneCatalog)> _load() async {
    final results = await Future.wait([
      ApiService.adminRequest('doctors/${widget.doctorId}'),
      TimezoneCatalog.load(),
    ]);
    return (results[0] as Map<String, dynamic>, results[1] as TimezoneCatalog);
  }

  void _reload() {
    final data = _load();
    setState(() {
      _data = data;
    });
  }

  String get _path => 'doctors/${widget.doctorId}';

  Future<void> _post(String action, {String? note}) => runAdminAction(
        context,
        () => ApiService.adminRequest(
          '$_path/$action',
          method: 'POST',
          body: note == null ? null : {'note': note},
        ),
        onDone: _reload,
      );

  Future<void> _approve(Map<String, dynamic> doctor) async {
    final note = await askNote(
      context,
      title: 'Approve ${Fmt.doctorName(doctor)}?',
      message: 'Only approve after checking licence ${doctor['licence_number']}. '
          'Approved doctors can be found by patients and see the data patients share with them.',
      confirmLabel: 'Approve',
    );
    if (note != null) await _post('approve', note: note);
  }

  Future<void> _reject(Map<String, dynamic> doctor) async {
    final approved = doctor['verification_status'] == 'approved';
    final note = await askNote(
      context,
      title: approved ? 'Withdraw approval?' : 'Reject ${Fmt.doctorName(doctor)}?',
      message: approved
          ? 'The doctor immediately loses access to all patient data, including prescriptions. '
              'They will see your reason when they log in.'
          : 'The doctor will see your reason when they log in.',
      label: 'Reason (shown to the doctor)',
      confirmLabel: approved ? 'Withdraw approval' : 'Reject',
      required: true,
      destructive: true,
    );
    if (note != null) await _post('reject', note: note);
  }

  Future<void> _reopen(Map<String, dynamic> doctor) async {
    final ok = await confirmAction(
      context,
      title: 'Review again?',
      message: '${Fmt.doctorName(doctor)} goes back to "pending" so the licence can be reviewed again.',
      confirmLabel: 'Move to pending',
    );
    if (ok) await _post('reopen');
  }

  Future<void> _suspend(Map<String, dynamic> doctor) async {
    final note = await askNote(
      context,
      title: 'Suspend ${Fmt.doctorName(doctor)}?',
      message: 'They are logged out on every device and cannot log in until reactivated. '
          'They will see the reason when they try to log in.',
      label: 'Reason (optional, shown to the doctor)',
      confirmLabel: 'Suspend',
      destructive: true,
    );
    if (note != null) await _post('suspend', note: note);
  }

  Future<void> _reactivate(Map<String, dynamic> doctor) async {
    final note = await askNote(
      context,
      title: 'Reactivate ${Fmt.doctorName(doctor)}?',
      message: 'They can log in again. Their verification status stays '
          '"${doctor['verification_status']}".',
      confirmLabel: 'Reactivate',
    );
    if (note != null) await _post('reactivate', note: note);
  }

  Future<void> _delete(Map<String, dynamic> doctor) async {
    final confirmed = await confirmPermanentDelete(
      context,
      title: 'Delete ${Fmt.doctorName(doctor)}?',
      message: 'This permanently deletes the doctor account with their private notes, '
          'notifications and access hours. Every patient\'s sharing with them ends, '
          'including colleagues and referrals they added, and those patients see this in their access log. '
          'Patients\' own records are not affected. To stop them temporarily, suspend the account instead.',
    );
    if (!confirmed || !mounted) return;
    await runAdminAction(
      context,
      () => ApiService.adminRequest(_path, method: 'DELETE'),
      onDone: () => context.go('/admin/doctors'),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<(Map<String, dynamic>, TimezoneCatalog)>(
      future: _data,
      onRetry: _reload,
      builder: (context, loaded) {
        final (data, zones) = loaded;
        final doctor = Map<String, dynamic>.from(data['doctor'] as Map);
        final stats = Map<String, dynamic>.from(data['stats'] as Map);
        final hours = AccessHours.from(data['prescription_access']);
        final defaultHours = AccessHours.from(data['default_prescription_access']);
        final status = '${doctor['account_status']}';
        final verification = '${doctor['verification_status']}';
        final active = doctor['is_active'] == true;
        final note = '${doctor['verification_note'] ?? ''}';

        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Row(
              children: [
                InitialsAvatar(doctor['full_name'], radius: 28),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        Fmt.doctorName(doctor),
                        style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
                      ),
                      Text('${doctor['specialty']} · licence ${doctor['licence_number']}'),
                    ],
                  ),
                ),
                StatusChip.auto(status),
              ],
            ),
            if (note.isNotEmpty) ...[
              const SizedBox(height: 12),
              HintText('Note shown to the doctor: $note', icon: Icons.sticky_note_2_outlined),
            ],
            const SizedBox(height: 16),
            Wrap(
              spacing: 10,
              runSpacing: 10,
              children: [
                if (verification != 'approved')
                  FilledButton.icon(
                    onPressed: () => _approve(doctor),
                    icon: const Icon(Icons.verified_outlined),
                    label: const Text('Approve'),
                  ),
                if (verification != 'rejected')
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(foregroundColor: Colors.red.shade700),
                    onPressed: () => _reject(doctor),
                    icon: const Icon(Icons.block_outlined),
                    label: Text(verification == 'approved' ? 'Withdraw approval' : 'Reject'),
                  ),
                if (verification == 'rejected')
                  OutlinedButton.icon(
                    onPressed: () => _reopen(doctor),
                    icon: const Icon(Icons.undo),
                    label: const Text('Move back to pending'),
                  ),
                if (active)
                  OutlinedButton.icon(
                    style: OutlinedButton.styleFrom(foregroundColor: Colors.red.shade700),
                    onPressed: () => _suspend(doctor),
                    icon: const Icon(Icons.pause_circle_outline),
                    label: const Text('Suspend account'),
                  )
                else
                  FilledButton.tonalIcon(
                    onPressed: () => _reactivate(doctor),
                    icon: const Icon(Icons.play_circle_outline),
                    label: const Text('Reactivate account'),
                  ),
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(foregroundColor: Colors.red.shade700),
                  onPressed: () => _delete(doctor),
                  icon: const Icon(Icons.delete_forever_outlined),
                  label: const Text('Delete account'),
                ),
              ],
            ),
            const SectionLabel('Account'),
            InfoCard({
              'Email': doctor['email'],
              'Phone': doctor['phone'],
              'Specialty': doctor['specialty'],
              'Licence number': doctor['licence_number'],
              'Registered': Fmt.dateTime(doctor['created_at']),
              'Approved on': doctor['verified_at'] == null ? 'Not approved' : Fmt.dateTime(doctor['verified_at']),
              'Account': active ? 'Active' : 'Suspended',
            }),
            const SectionLabel('Work on Htrack26'),
            TileGrid(
              children: [
                StatTile(
                  label: 'Patients sharing with them now',
                  value: stats['active_patients'],
                  icon: Icons.people_alt_outlined,
                ),
                StatTile(
                  label: 'Private notes written',
                  value: stats['notes_written'],
                  icon: Icons.sticky_note_2_outlined,
                  color: Colors.indigo,
                ),
                StatTile(
                  label: 'Referrals sent',
                  value: stats['referrals_sent'],
                  icon: Icons.forward_to_inbox_outlined,
                  color: Colors.blueGrey,
                ),
              ],
            ),
            const SectionLabel('Prescription and report access'),
            if (status != 'approved')
              const Padding(
                padding: EdgeInsets.only(bottom: 10),
                child: HintText(
                  'This doctor is not approved and active, so they cannot open prescriptions or reports '
                  'whatever the hours. You can still prepare their hours now.',
                  icon: Icons.info_outline,
                ),
              ),
            AccessStatusBanner(hours, title: 'Right now · ${hours.sourceLabel}'),
            const SizedBox(height: 12),
            _HoursSection(
              key: ValueKey('${hours.data['source']}|${hours.data['updated_at']}|${defaultHours.data['updated_at']}'),
              doctorPath: _path,
              hours: hours,
              defaultHours: defaultHours,
              zones: zones,
              onChanged: _reload,
            ),
          ],
        );
      },
    );
  }
}

class _HoursSection extends StatefulWidget {
  final String doctorPath;
  final AccessHours hours;
  final AccessHours defaultHours;
  final TimezoneCatalog zones;
  final VoidCallback onChanged;

  const _HoursSection({
    super.key,
    required this.doctorPath,
    required this.hours,
    required this.defaultHours,
    required this.zones,
    required this.onChanged,
  });

  @override
  State<_HoursSection> createState() => _HoursSectionState();
}

class _HoursSectionState extends State<_HoursSection> {
  late String _mode = widget.hours.source == 'custom' ? 'custom' : 'default';
  bool _busy = false;

  Future<void> _useDefault() async {
    setState(() => _busy = true);
    await runAdminAction(
      context,
      () => ApiService.adminRequest('${widget.doctorPath}/prescription-access', method: 'DELETE'),
      onDone: widget.onChanged,
    );
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _saveCustom(Map<String, dynamic> body) async {
    final response = await ApiService.adminRequest(
      '${widget.doctorPath}/prescription-access',
      method: 'PUT',
      body: body,
    );
    if (!mounted) return;
    showSnack(context, '${response['message']}');
    widget.onChanged();
  }

  @override
  Widget build(BuildContext context) {
    final hasCustom = widget.hours.source == 'custom';
    final defaults = widget.defaultHours;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SegmentedButton<String>(
          segments: const [
            ButtonSegment(
              value: 'default',
              label: Text('Default hours'),
              icon: Icon(Icons.groups_outlined),
            ),
            ButtonSegment(
              value: 'custom',
              label: Text('Hours for this doctor'),
              icon: Icon(Icons.person_outline),
            ),
          ],
          selected: {_mode},
          onSelectionChanged: _busy ? null : (selection) => setState(() => _mode = selection.first),
        ),
        const SizedBox(height: 12),
        if (_mode == 'default') ...[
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
                    defaults.hasHours ? 'Default hours: ${defaults.summary}' : 'No default hours are set.',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  const SizedBox(height: 6),
                  HintText(
                    defaults.hasHours
                        ? 'Every doctor without their own hours follows these. '
                            'Changing them affects all those doctors.'
                        : 'Doctors following the default cannot open prescriptions or reports until you set default hours.',
                  ),
                  const SizedBox(height: 12),
                  Wrap(
                    spacing: 10,
                    runSpacing: 10,
                    children: [
                      if (hasCustom)
                        FilledButton.icon(
                          onPressed: _busy ? null : _useDefault,
                          icon: const Icon(Icons.swap_horiz),
                          label: const Text('Switch this doctor to the default hours'),
                        ),
                      OutlinedButton.icon(
                        onPressed: () => context.go('/admin/prescription-access'),
                        icon: const Icon(Icons.edit_calendar_outlined),
                        label: Text(defaults.hasHours ? 'Edit default hours' : 'Set default hours'),
                      ),
                    ],
                  ),
                  if (!hasCustom) ...[
                    const SizedBox(height: 8),
                    const HintText('This doctor already follows the default hours.', icon: Icons.check),
                  ],
                ],
              ),
            ),
          ),
        ] else ...[
          if (!hasCustom)
            const Padding(
              padding: EdgeInsets.only(bottom: 10),
              child: HintText(
                'This doctor follows the default hours. Save below to give them their own hours instead.',
                icon: Icons.info_outline,
              ),
            ),
          ScheduleEditor(
            initial: hasCustom ? widget.hours.data : (defaults.hasHours ? defaults.data : null),
            defaultTimezone: widget.zones.defaultZone,
            timezones: widget.zones.zones,
            saveLabel: hasCustom ? 'Save hours' : 'Save hours for this doctor',
            startDirty: !hasCustom,
            onSave: _saveCustom,
          ),
        ],
      ],
    );
  }
}
