import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/services/report_file_opener/report_file_opener.dart';
import 'package:htrack26/shared/widgets/lab_widgets.dart';

/// One uploaded report: the values saved from it with their status, and
/// actions to open the file, review the values again or delete it.
class ReportDetailPage extends StatefulWidget {
  final int reportId;

  const ReportDetailPage({super.key, required this.reportId});

  @override
  State<ReportDetailPage> createState() => _ReportDetailPageState();
}

class _ReportDetailPageState extends State<ReportDetailPage> {
  late Future<_ReportData> _data = _load();
  bool _busy = false;

  Future<_ReportData> _load() async {
    final patientId = await ApiService.currentPatientId();
    final reports = await ApiService.getPatientReports(patientId);
    final report = reports.where((r) => '${r['id']}' == '${widget.reportId}').firstOrNull;
    if (report == null) throw Exception('This report was not found. It may have been deleted.');
    final results = await ApiService.patientRequest('results');
    final values = [
      for (final r in results['results'] as List? ?? [])
        if ('${r['report_id']}' == '${widget.reportId}') Map<String, dynamic>.from(r as Map),
    ];
    return _ReportData(patientId, report, values);
  }

  void _message(String text, {bool error = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(text.replaceFirst('Exception: ', '')),
      backgroundColor: error ? Colors.red.shade700 : Colors.teal,
    ));
  }

  Future<void> _open(_ReportData d) async {
    setState(() => _busy = true);
    try {
      await openReportFile(
        fileName: '${d.report['original_filename'] ?? 'report'}',
        mimeType: '${d.report['file_type'] ?? 'application/octet-stream'}',
        loadBytes: () => ApiService.getPatientReportFile(patientId: d.patientId, reportId: widget.reportId),
      );
    } catch (e) {
      _message('Could not open report: $e', error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _delete(_ReportData d) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete this report?'),
        content: Text(
          'This permanently deletes ${d.report['original_filename'] ?? 'the report'}'
          '${d.values.isEmpty ? '' : ' and the ${d.values.length} value(s) saved from it'}. '
          'Values you added by hand are not affected.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.red.shade700),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => _busy = true);
    try {
      await ApiService.deletePatientReport(patientId: d.patientId, reportId: widget.reportId);
      _message('Report deleted.');
      if (mounted) context.go('/reports');
    } catch (e) {
      _message('$e', error: true);
      if (mounted) setState(() => _busy = false);
    }
  }

  Widget _valueTile(Map<String, dynamic> r) {
    final reading = LabReading.fromResult(r);
    final name = '${r['test_name']}';
    final unit = '${r['unit']}';
    return ListTile(
      title: Text(name),
      subtitle: Text(
        '${fmtNum(reading.value)} $unit · normal ${rangeText(reading.low, reading.high)}'
        '${reading.reportedName != null && reading.reportedName != name ? '\nPrinted as "${reading.reportedName}"' : ''}',
      ),
      trailing: RangeChip(reading.status),
      onTap: () => context.go(Uri(path: '/trends/test', queryParameters: {'name': name, 'unit': unit}).toString()),
    );
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<_ReportData>(
      future: _data,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(
            child: Column(mainAxisSize: MainAxisSize.min, children: [
              Text('${snapshot.error}'.replaceFirst('Exception: ', ''), textAlign: TextAlign.center),
              TextButton(onPressed: () => setState(() => _data = _load()), child: const Text('Retry')),
            ]),
          );
        }
        final d = snapshot.data!;
        final out = d.values.where((r) => LabReading.fromResult(r).status.isOut).length;
        final created = DateTime.tryParse('${d.report['created_at']}');
        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text('${d.report['original_filename'] ?? 'Report'}', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 4),
            Text(
              [
                if (created != null) 'Uploaded ${longDate(created.toLocal())}',
                '${d.values.length} value(s) saved',
                if (d.values.isNotEmpty) '$out out of range',
              ].join(' · '),
              style: TextStyle(color: Colors.grey.shade700),
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 10,
              runSpacing: 8,
              children: [
                OutlinedButton.icon(
                  onPressed: _busy ? null : () => _open(d),
                  icon: const Icon(Icons.open_in_new),
                  label: const Text('Open file'),
                ),
                FilledButton.icon(
                  onPressed: _busy ? null : () => context.go('/reports/${widget.reportId}/review'),
                  icon: const Icon(Icons.fact_check_outlined),
                  label: Text(d.values.isEmpty ? 'Review test values' : 'Read values again'),
                ),
                TextButton.icon(
                  style: TextButton.styleFrom(foregroundColor: Colors.red.shade700),
                  onPressed: _busy ? null : () => _delete(d),
                  icon: const Icon(Icons.delete_outline),
                  label: const Text('Delete report'),
                ),
              ],
            ),
            const SizedBox(height: 16),
            if (d.values.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('No values from this report are saved yet. Use "Review test values" to read them.'),
                ),
              )
            else
              Card(child: Column(children: [for (final r in d.values) _valueTile(r)])),
          ],
        );
      },
    );
  }
}

class _ReportData {
  final int patientId;
  final Map<String, dynamic> report;
  final List<Map<String, dynamic>> values;

  _ReportData(this.patientId, this.report, this.values);
}
