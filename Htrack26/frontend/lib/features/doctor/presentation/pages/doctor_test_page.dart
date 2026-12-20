import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/lab_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// Screen 25: one shared test over time, the trend rules that fired, private notes.
class DoctorTestPage extends StatefulWidget {
  final int patientId;
  final String testName;

  const DoctorTestPage({
    super.key,
    required this.patientId,
    required this.testName,
  });

  @override
  State<DoctorTestPage> createState() => _DoctorTestPageState();
}

class _DoctorTestPageState extends State<DoctorTestPage> {
  final _note = TextEditingController();
  bool _saving = false;
  int? _deletingNoteId;
  late Future<Map<String, dynamic>> _detail;

  @override
  void initState() {
    super.initState();
    _detail = _load();
  }

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<Map<String, dynamic>> _load() => ApiService.doctorRequest(
        'patients/${widget.patientId}/test',
        query: {'name': widget.testName},
      );

  void _reload() => setState(() => _detail = _load());

  Future<void> _saveNote() async {
    final text = _note.text.trim();
    if (text.isEmpty || _saving) return;
    setState(() => _saving = true);
    try {
      await ApiService.doctorRequest(
        'patients/${widget.patientId}/notes',
        method: 'POST',
        body: {'test_name': widget.testName, 'note': text},
      );
      _note.clear();
      if (mounted) _reload();
    } catch (e) {
      if (mounted) showSnack(context, Fmt.errorText(e), isError: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _deleteNote(Map<String, dynamic> note) async {
    final id = int.tryParse('${note['id']}');
    if (id == null || _deletingNoteId != null) return;
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete this note?'),
        content: const Text('This permanently deletes your private note.'),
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
    setState(() => _deletingNoteId = id);
    try {
      await ApiService.doctorRequest('notes/$id', method: 'DELETE');
      if (!mounted) return;
      showSnack(context, 'Note deleted.');
      _reload();
    } catch (e) {
      if (mounted) showSnack(context, Fmt.errorText(e), isError: true);
    } finally {
      if (mounted) setState(() => _deletingNoteId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _detail,
      onRetry: _reload,
      builder: (context, data) {
        final patient = Map<String, dynamic>.from(data['patient'] as Map);
        final latest = data['latest'] is Map ? data['latest'] as Map : null;
        final results = mapList(data['results']);
        final rules = mapList(data['rules']);
        final notes = mapList(data['notes']);
        final trend = '${data['trend']}';

        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(
              '${patient['full_name']} · ${patient['patient_code'] ?? ''}',
              style: TextStyle(color: Colors.grey.shade700),
            ),
            const SizedBox(height: 4),
            Row(
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Expanded(
                  child: Text(
                    widget.testName,
                    style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                  ),
                ),
                if (latest != null)
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Text(
                        Fmt.value(latest['value'], latest['unit']),
                        style: const TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
                      ),
                      Text(
                        Fmt.date(latest['test_date']),
                        style: TextStyle(color: Colors.grey.shade700, fontSize: 12),
                      ),
                    ],
                  ),
              ],
            ),
            const SizedBox(height: 12),
            Card(
              color: Colors.white,
              elevation: 0,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        const Text('Possible trend', style: TextStyle(fontWeight: FontWeight.w600)),
                        const Spacer(),
                        StatusChip.auto(trend),
                      ],
                    ),
                    const SizedBox(height: 12),
                    if (results.isNotEmpty)
                      SizedBox(
                        height: 220,
                        width: double.infinity,
                        child: LabChart(
                          series: LabSeries(
                            name: widget.testName,
                            unit: '${results.last['unit']}',
                            readings: [for (final r in results) LabReading.fromResult(r)],
                          ),
                        ),
                      ),
                    const SizedBox(height: 8),
                    for (final r in results.reversed)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 3),
                        child: Row(
                          children: [
                            Text(Fmt.date(r['test_date'])),
                            const Spacer(),
                            RangeChip(LabReading.fromResult(r).status),
                            const SizedBox(width: 10),
                            Text(
                              Fmt.value(r['value'], r['unit']),
                              style: const TextStyle(fontWeight: FontWeight.w600),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
              ),
            ),
            const SectionLabel('Rules that fired'),
            Card(
              color: Colors.white,
              elevation: 0,
              child: Column(
                children: [
                  for (final rule in rules)
                    ListTile(
                      dense: true,
                      leading: Icon(
                        rule['fired'] == true ? Icons.error_outline : Icons.check_circle_outline,
                        color: rule['fired'] == true ? Colors.orange.shade800 : Colors.grey,
                      ),
                      title: Text('${rule['rule']}'),
                      trailing: Text(
                        '${rule['detail']}',
                        style: TextStyle(
                          color: rule['fired'] == true ? Colors.orange.shade800 : Colors.grey.shade700,
                          fontWeight: rule['fired'] == true ? FontWeight.w600 : FontWeight.normal,
                        ),
                      ),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 6),
            const HintText(
              'The green band is the lab reference range from the latest report, where the patient recorded one. '
              'Values are entered or read from reports by the patient.',
            ),
            const SectionLabel('Private note'),
            TextField(
              controller: _note,
              enabled: !_saving,
              maxLines: 3,
              maxLength: 2000,
              decoration: const InputDecoration(
                hintText: 'Add a note for your own records',
                filled: true,
                fillColor: Colors.white,
                border: OutlineInputBorder(borderSide: BorderSide.none),
              ),
            ),
            Align(
              alignment: Alignment.centerRight,
              child: FilledButton(
                onPressed: _saving ? null : _saveNote,
                child: const Text('Save note'),
              ),
            ),
            for (final n in notes)
              Card(
                color: Colors.white,
                elevation: 0,
                child: ListTile(
                  title: Text('${n['note']}'),
                  subtitle: Text(Fmt.dateTime(n['created_at'])),
                  trailing: _deletingNoteId == int.tryParse('${n['id']}')
                      ? const SizedBox(
                          width: 20,
                          height: 20,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : IconButton(
                          tooltip: 'Delete note',
                          icon: Icon(Icons.delete_outline, color: Colors.red.shade700),
                          onPressed: _deletingNoteId != null ? null : () => _deleteNote(n),
                        ),
                ),
              ),
            const SizedBox(height: 16),
            const HintText(
              'Alerts show possible trends only. Clinical judgement stays with you.',
              icon: Icons.info_outline,
            ),
          ],
        );
      },
    );
  }
}
