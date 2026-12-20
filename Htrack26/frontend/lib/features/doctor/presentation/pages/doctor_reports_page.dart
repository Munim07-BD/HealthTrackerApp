import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/services/report_file_opener/report_file_opener.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/access_hours_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// What the page shows: the reports, or why they are locked right now.
class _Result {
  final Map<String, dynamic>? data;
  final String? lockedReason;
  final AccessHours hours;

  const _Result({this.data, this.lockedReason, required this.hours});
}

/// A shared patient's uploaded medical reports. Only opens if an admin gave
/// this doctor report access, inside their hours, and every view is logged for the patient.
class DoctorReportsPage extends StatefulWidget {
  final int patientId;

  const DoctorReportsPage({super.key, required this.patientId});

  @override
  State<DoctorReportsPage> createState() => _DoctorReportsPageState();
}

class _DoctorReportsPageState extends State<DoctorReportsPage> {
  late Future<_Result> _result = _load();
  int? _openingId;

  Future<_Result> _load() async {
    try {
      final data = await ApiService.doctorRequest(
        'patients/${widget.patientId}/reports',
        query: {'limit': '100'},
      );
      return _Result(data: data, hours: AccessHours.from(data['report_access']));
    } catch (e) {
      // Locked (no report access, outside hours, or no patient grant): explain, with the doctor's hours.
      final reason = Fmt.errorText(e);
      final access = await ApiService.doctorRequest('prescription-access');
      final mine = Map<String, dynamic>.from(access['prescription_access'] as Map? ?? const {});
      return _Result(lockedReason: reason, hours: AccessHours.from(mine['report_access']));
    }
  }

  void _reload() => setState(() => _result = _load());

  Future<void> _open(Map<String, dynamic> report) async {
    final id = int.tryParse('${report['id']}');
    if (id == null || _openingId != null) return;
    setState(() => _openingId = id);
    try {
      await openReportFile(
        fileName: '${report['original_filename'] ?? 'report'}',
        mimeType: '${report['file_type'] ?? 'application/octet-stream'}',
        loadBytes: () => ApiService.getDoctorReportFile(patientId: widget.patientId, reportId: id),
      );
    } catch (e) {
      if (mounted) showSnack(context, 'Could not open the report: ${Fmt.errorText(e)}', isError: true);
    } finally {
      if (mounted) setState(() => _openingId = null);
    }
  }

  static String _size(Object? value) {
    final bytes = int.tryParse('$value') ?? 0;
    if (bytes < 1024) return '$bytes B';
    if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
    return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<_Result>(
      future: _result,
      onRetry: _reload,
      builder: (context, result) {
        final data = result.data;
        if (data == null) return _locked(result);

        final patient = Map<String, dynamic>.from(data['patient'] as Map);
        final reports = mapList(data['reports']);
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
              AccessStatusBanner(result.hours, title: 'Your report access'),
              SectionLabel('Medical reports (${data['total_reports']})'),
              if (reports.isEmpty)
                const HintText('This patient has not uploaded any medical reports.')
              else
                for (final r in reports)
                  Card(
                    color: Colors.white,
                    elevation: 0,
                    margin: const EdgeInsets.only(bottom: 10),
                    child: ListTile(
                      leading: Icon(
                        '${r['file_type']}' == 'application/pdf' ? Icons.picture_as_pdf : Icons.image,
                        color: Colors.teal,
                        size: 30,
                      ),
                      title: Text(
                        '${r['original_filename']}',
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                      subtitle: Text('Uploaded ${Fmt.date(r['created_at'])} · ${_size(r['file_size'])}'),
                      trailing: TextButton.icon(
                        onPressed: _openingId != null ? null : () => _open(r),
                        icon: _openingId == int.tryParse('${r['id']}')
                            ? const SizedBox(
                                width: 18,
                                height: 18,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Icon(Icons.open_in_new),
                        label: const Text('Open'),
                      ),
                    ),
                  ),
              const SizedBox(height: 16),
              const HintText(
                "Viewing this list and opening each report is recorded in the patient's access log.",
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
                  'Medical reports are locked right now',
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
        AccessStatusBanner(result.hours, title: 'Your report access hours'),
        const SizedBox(height: 12),
        const HintText(
          'Htrack26 admins decide whether you may open patients\' medical reports, and in which hours. '
          'Contact them if you need access.',
          icon: Icons.info_outline,
        ),
      ],
    );
  }
}
