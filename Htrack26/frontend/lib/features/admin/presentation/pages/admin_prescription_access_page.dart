import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/features/admin/presentation/widgets/admin_widgets.dart';
import 'package:htrack26/features/admin/presentation/widgets/schedule_editor.dart';
import 'package:htrack26/shared/widgets/access_hours_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// The default access hours for prescriptions and medical reports, and every approved doctor's hours.
class AdminPrescriptionAccessPage extends StatefulWidget {
  const AdminPrescriptionAccessPage({super.key});

  @override
  State<AdminPrescriptionAccessPage> createState() => _AdminPrescriptionAccessPageState();
}

class _AdminPrescriptionAccessPageState extends State<AdminPrescriptionAccessPage> {
  late Future<(Map<String, dynamic>, TimezoneCatalog)> _data = _load();
  String _filter = 'all';

  Future<(Map<String, dynamic>, TimezoneCatalog)> _load() async {
    final results = await Future.wait([
      ApiService.adminRequest('prescription-access'),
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

  Future<void> _saveDefault(Map<String, dynamic> body) async {
    final response = await ApiService.adminRequest('prescription-access/default', method: 'PUT', body: body);
    if (!mounted) return;
    showSnack(context, '${response['message']}');
    _reload();
  }

  Future<void> _removeDefault() async {
    final ok = await confirmAction(
      context,
      title: 'Remove the default hours?',
      message: 'Doctors without their own hours will no longer be able to open any prescriptions or reports '
          'until you set default hours again.',
      confirmLabel: 'Remove default hours',
      destructive: true,
    );
    if (!ok || !mounted) return;
    await runAdminAction(
      context,
      () => ApiService.adminRequest('prescription-access/default', method: 'DELETE'),
      onDone: _reload,
    );
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<(Map<String, dynamic>, TimezoneCatalog)>(
      future: _data,
      onRetry: _reload,
      builder: (context, loaded) {
        final (data, zones) = loaded;
        final defaultHours = AccessHours.from(data['default']);
        final doctors = mapList(data['doctors']);
        final shown = doctors.where((d) {
          final source = AccessHours.from(d['prescription_access']).source;
          return _filter == 'all' || (_filter == 'custom' ? source == 'custom' : source != 'custom');
        }).toList();
        final openCount = doctors.where((d) => AccessHours.from(d['prescription_access']).openNow).length;

        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            const _HowItWorks(),
            const SectionLabel('Default hours'),
            const HintText(
              'Used by every doctor who does not have their own hours. '
              'Give a doctor their own hours (or turn access off for them) from their page.',
            ),
            const SizedBox(height: 10),
            AccessStatusBanner(
              defaultHours,
              title: 'Default hours right now',
              trailing: defaultHours.hasHours
                  ? IconButton(
                      tooltip: 'Remove default hours',
                      icon: const Icon(Icons.delete_outline),
                      onPressed: _removeDefault,
                    )
                  : null,
            ),
            const SizedBox(height: 12),
            ScheduleEditor(
              key: ValueKey('default|${defaultHours.data['updated_at']}'),
              initial: defaultHours.hasHours ? defaultHours.data : null,
              defaultTimezone: zones.defaultZone,
              timezones: zones.zones,
              saveLabel: 'Save default hours',
              onSave: _saveDefault,
            ),
            SectionLabel('Approved doctors ($openCount of ${doctors.length} open now)'),
            Wrap(
              spacing: 8,
              children: [
                for (final (value, label) in const [
                  ('all', 'All'),
                  ('default', 'Following default'),
                  ('custom', 'Own hours'),
                ])
                  ChoiceChip(
                    label: Text(label),
                    selected: _filter == value,
                    onSelected: (_) => setState(() => _filter = value),
                  ),
              ],
            ),
            const SizedBox(height: 10),
            if (doctors.isEmpty)
              const EmptyCard(
                icon: Icons.medical_services_outlined,
                title: 'No approved doctors yet',
                message: 'Approve doctors on the Doctors page; their hours will show here.',
              )
            else if (shown.isEmpty)
              const HintText('No doctors match this filter.')
            else
              for (final doctor in shown) _DoctorHoursTile(doctor),
          ],
        );
      },
    );
  }
}

class _DoctorHoursTile extends StatelessWidget {
  final Map<String, dynamic> doctor;

  const _DoctorHoursTile(this.doctor);

  @override
  Widget build(BuildContext context) {
    final hours = AccessHours.from(doctor['prescription_access']);
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        leading: InitialsAvatar(doctor['full_name']),
        title: Text(Fmt.doctorName(doctor)),
        subtitle: Text('${doctor['specialty']} · ${hours.sourceLabel}\n${hours.summary}'),
        isThreeLine: true,
        trailing: StatusChip.auto(hours.stateLabel),
        onTap: () => context.go('/admin/doctors/${doctor['id']}'),
      ),
    );
  }
}

class _HowItWorks extends StatelessWidget {
  const _HowItWorks();

  @override
  Widget build(BuildContext context) {
    return Card(
      color: Colors.teal.withValues(alpha: 0.07),
      elevation: 0,
      margin: EdgeInsets.zero,
      child: const Padding(
        padding: EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'When can doctors open saved prescriptions and medical reports?',
              style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
            ),
            SizedBox(height: 8),
            HintText('Only approved, active doctors, and only for patients who currently share data with them.',
                icon: Icons.verified_user_outlined),
            SizedBox(height: 6),
            HintText('Only what you turn on (prescriptions, medical reports or both), and only inside the hours '
                'set here (the default) or on the doctor\'s own page.',
                icon: Icons.schedule_outlined),
            SizedBox(height: 6),
            HintText('Every time a doctor opens prescriptions or a report, it is written to the patient\'s access log.',
                icon: Icons.visibility_outlined),
          ],
        ),
      ),
    );
  }
}
