import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/access_hours_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// What the page shows: the prescriptions, or why they are locked right now.
class _Result {
  final Map<String, dynamic>? data;
  final String? lockedReason;
  final AccessHours hours;

  const _Result({this.data, this.lockedReason, required this.hours});
}

/// A shared patient's saved prescriptions. Only opens inside the access
/// hours an admin set for this doctor, and every view is logged for the patient.
class DoctorPrescriptionsPage extends StatefulWidget {
  final int patientId;

  const DoctorPrescriptionsPage({super.key, required this.patientId});

  @override
  State<DoctorPrescriptionsPage> createState() => _DoctorPrescriptionsPageState();
}

class _DoctorPrescriptionsPageState extends State<DoctorPrescriptionsPage> {
  late Future<_Result> _result = _load();

  Future<_Result> _load() async {
    try {
      final data = await ApiService.doctorRequest(
        'patients/${widget.patientId}/prescriptions',
        query: {'limit': '100'},
      );
      return _Result(data: data, hours: AccessHours.from(data['prescription_access']));
    } catch (e) {
      // Locked (outside hours, or no access): explain, with the doctor's hours.
      final reason = Fmt.errorText(e);
      final access = await ApiService.doctorRequest('prescription-access');
      return _Result(lockedReason: reason, hours: AccessHours.from(access['prescription_access']));
    }
  }

  void _reload() => setState(() => _result = _load());

  @override
  Widget build(BuildContext context) {
    return AsyncBody<_Result>(
      future: _result,
      onRetry: _reload,
      builder: (context, result) {
        final data = result.data;
        if (data == null) return _locked(result);

        final patient = Map<String, dynamic>.from(data['patient'] as Map);
        final prescriptions = mapList(data['prescriptions']);
        return RefreshIndicator(
          onRefresh: () async {
            _reload();
            await _result.catchError((_) => const _Result(hours: AccessHours({})));
          },
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              Text(
                '${patient['full_name']}',
                style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
              ),
              Text('${patient['patient_code'] ?? ''}', style: TextStyle(color: Colors.grey.shade700)),
              const SizedBox(height: 14),
              AccessStatusBanner(result.hours, title: 'Your prescription access'),
              SectionLabel('Saved prescriptions (${data['total_prescriptions']})'),
              if (prescriptions.isEmpty)
                const HintText('This patient has no saved prescriptions.')
              else
                for (final p in prescriptions)
                  Card(
                    color: Colors.white,
                    elevation: 0,
                    margin: const EdgeInsets.only(bottom: 10),
                    child: ExpansionTile(
                      leading: const Icon(Icons.receipt_long_outlined, color: Colors.teal),
                      title: Text(
                        '${p['doctor_name']}',
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                      subtitle: Text('Prescribed ${Fmt.date(p['prescribed_date'])}'),
                      childrenPadding: const EdgeInsets.fromLTRB(20, 0, 20, 18),
                      expandedCrossAxisAlignment: CrossAxisAlignment.start,
                      children: [SelectableText('${p['prescription_details']}')],
                    ),
                  ),
              const SizedBox(height: 16),
              const HintText(
                "This view was recorded in the patient's access log.",
                icon: Icons.visibility_outlined,
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _locked(_Result result) {
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Card(
          color: Colors.white,
          elevation: 0,
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              children: [
                Icon(Icons.lock_clock_outlined, size: 46, color: Colors.blueGrey.shade400),
                const SizedBox(height: 12),
                const Text(
                  'Prescriptions are locked right now',
                  style: TextStyle(fontSize: 17, fontWeight: FontWeight.bold),
                ),
                const SizedBox(height: 8),
                Text(
                  result.lockedReason ?? '',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: Colors.grey.shade700),
                ),
                const SizedBox(height: 14),
                OutlinedButton.icon(
                  onPressed: _reload,
                  icon: const Icon(Icons.refresh),
                  label: const Text('Try again'),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        AccessStatusBanner(result.hours, title: 'Your prescription access hours'),
        const SizedBox(height: 12),
        const HintText(
          'Htrack26 admins set the hours in which you may open patients\' prescriptions. '
          'Contact them if you need different hours.',
          icon: Icons.info_outline,
        ),
      ],
    );
  }
}
