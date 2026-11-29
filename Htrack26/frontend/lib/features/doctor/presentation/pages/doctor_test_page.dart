import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/features/patient/presentation/widgets/result_plot.dart';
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
                    SizedBox(
                      height: 160,
                      width: double.infinity,
                      child: CustomPaint(
                        painter: ResultPlot(
                          results.map((r) => (r['value'] as num).toDouble()).toList(),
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
              'Reference ranges are not recorded yet, so there is no out-of-range rule.',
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
