import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/shared/widgets/lab_widgets.dart';

/// Shows the values read from one report as editable rows. The patient checks
/// them against the paper report, fixes or removes rows, and saves them all
/// at once.
class ReportReviewPage extends StatefulWidget {
  final int reportId;

  const ReportReviewPage({super.key, required this.reportId});

  @override
  State<ReportReviewPage> createState() => _ReportReviewPageState();
}

class _ReviewRow {
  final TextEditingController name;
  final TextEditingController value;
  final TextEditingController unit;
  final TextEditingController low;
  final TextEditingController high;
  final String? reportedName;
  final String? source;
  final String? check;

  _ReviewRow({
    String name = '',
    String value = '',
    String unit = '',
    String low = '',
    String high = '',
    this.reportedName,
    this.source,
    this.check,
  })  : name = TextEditingController(text: name),
        value = TextEditingController(text: value),
        unit = TextEditingController(text: unit),
        low = TextEditingController(text: low),
        high = TextEditingController(text: high);

  factory _ReviewRow.fromCandidate(Map<String, dynamic> c) {
    String text(Object? v) {
      final n = toDouble(v);
      return n == null ? '' : fmtNum(n);
    }

    return _ReviewRow(
      name: '${c['test_name'] ?? ''}',
      value: text(c['value']),
      unit: '${c['unit'] ?? ''}',
      low: text(c['reference_low']),
      high: text(c['reference_high']),
      reportedName: c['reported_name'] as String?,
      source: c['source'] == null ? null : '${c['source']} (page ${c['page'] ?? '?'})',
      check: c['check'] as String?,
    );
  }

  RangeStatus? get status {
    final v = double.tryParse(value.text.trim());
    if (v == null) return null;
    return rangeStatus(v, double.tryParse(low.text.trim()), double.tryParse(high.text.trim()));
  }

  void dispose() {
    for (final c in [name, value, unit, low, high]) {
      c.dispose();
    }
  }
}

class _ReportReviewPageState extends State<ReportReviewPage> {
  final _formKey = GlobalKey<FormState>();
  final List<_ReviewRow> _rows = [];
  DateTime _date = DateTime.now();
  bool _loading = true;
  bool _saving = false;
  String? _error;
  String _reportName = 'Report';
  int _alreadySaved = 0;
  String? _notice;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final r in _rows) {
      r.dispose();
    }
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final patientId = await ApiService.currentPatientId();
      final reports = await ApiService.getPatientReports(patientId);
      final report = reports.where((r) => '${r['id']}' == '${widget.reportId}').firstOrNull;
      if (report == null) throw Exception('This report was not found.');
      final created = DateTime.tryParse('${report['created_at']}');
      final result = await ApiService.patientRequest('reports/${widget.reportId}/extract');
      final candidates = List<Map<String, dynamic>>.from(result['candidates'] as List? ?? []);
      final saved = await ApiService.patientRequest('results');
      final alreadySaved = (saved['results'] as List? ?? [])
          .where((r) => '${r['report_id']}' == '${widget.reportId}')
          .length;
      if (!mounted) return;
      setState(() {
        _reportName = '${report['original_filename'] ?? 'Report'}';
        _alreadySaved = alreadySaved;
        _notice = result['notice'] as String?;
        if (created != null) _date = DateTime(created.year, created.month, created.day);
        for (final r in _rows) {
          r.dispose();
        }
        _rows
          ..clear()
          ..addAll(candidates.map(_ReviewRow.fromCandidate));
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = '$e'.replaceFirst('Exception: ', '');
      });
    }
  }

  Future<void> _pickDate() async {
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: _date.isAfter(now) ? now : _date,
      firstDate: DateTime(1900),
      lastDate: now,
      helpText: 'Date of the test',
    );
    if (picked != null) setState(() => _date = picked);
  }

  String get _isoDate =>
      '${_date.year}-${_date.month.toString().padLeft(2, '0')}-${_date.day.toString().padLeft(2, '0')}';

  Future<void> _save() async {
    if (_rows.isEmpty || !_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final results = [
        for (final r in _rows)
          {
            'test_name': r.name.text.trim(),
            if (r.reportedName != null) 'reported_name': r.reportedName,
            'value': double.parse(r.value.text.trim()),
            'unit': r.unit.text.trim(),
            'test_date': _isoDate,
            'report_id': widget.reportId,
            if (r.low.text.trim().isNotEmpty) 'reference_low': double.parse(r.low.text.trim()),
            if (r.high.text.trim().isNotEmpty) 'reference_high': double.parse(r.high.text.trim()),
          },
      ];
      final response = await ApiService.patientRequest(
        'results/batch',
        method: 'POST',
        body: {'report_id': widget.reportId, 'results': results},
      );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('${response['message'] ?? 'Saved.'}'),
        backgroundColor: Colors.teal,
      ));
      context.go('/reports/${widget.reportId}');
    } catch (e) {
      if (!mounted) return;
      setState(() => _saving = false);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('$e'.replaceFirst('Exception: ', '')),
        backgroundColor: Colors.red.shade700,
      ));
    }
  }

  String? _required(String? v) => (v ?? '').trim().isEmpty ? 'Required' : null;

  String? _number(String? v, {bool required = false}) {
    final text = (v ?? '').trim();
    if (text.isEmpty) return required ? 'Required' : null;
    return double.tryParse(text)?.isFinite == true ? null : 'Number';
  }

  Widget _field(TextEditingController c, String label, {String? Function(String?)? validator, bool number = false}) {
    return TextFormField(
      controller: c,
      enabled: !_saving,
      validator: validator,
      onChanged: (_) => setState(() {}),
      keyboardType: number ? const TextInputType.numberWithOptions(decimal: true, signed: true) : null,
      decoration: InputDecoration(labelText: label, isDense: true, border: const OutlineInputBorder()),
    );
  }

  Widget _warning(String text, {double top = 12}) {
    return Padding(
      padding: EdgeInsets.only(top: top, right: 8),
      child: Container(
        padding: const EdgeInsets.all(10),
        decoration: BoxDecoration(
          color: Colors.orange.withValues(alpha: 0.08),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.warning_amber_rounded, size: 18, color: Colors.orange.shade900),
            const SizedBox(width: 8),
            Expanded(child: Text(text, style: TextStyle(color: Colors.orange.shade900))),
          ],
        ),
      ),
    );
  }

  Widget _rowCard(int index) {
    final r = _rows[index];
    final status = r.status;
    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 10, 6, 14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    r.source ?? 'Added by you',
                    style: TextStyle(color: Colors.grey.shade700, fontSize: 12),
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (status != null) RangeChip(status),
                IconButton(
                  tooltip: 'Remove this row',
                  icon: Icon(Icons.close, color: Colors.red.shade700),
                  onPressed: _saving ? null : () => setState(() => _rows.removeAt(index).dispose()),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: Wrap(
                spacing: 10,
                runSpacing: 10,
                children: [
                  SizedBox(width: 220, child: _field(r.name, 'Test name', validator: _required)),
                  SizedBox(width: 110, child: _field(r.value, 'Value', number: true, validator: (v) => _number(v, required: true))),
                  SizedBox(width: 110, child: _field(r.unit, 'Unit', validator: _required)),
                  SizedBox(width: 100, child: _field(r.low, 'Range from', number: true, validator: _number)),
                  SizedBox(width: 100, child: _field(r.high, 'Range to', number: true, validator: _number)),
                ],
              ),
            ),
            if (r.check != null) _warning(r.check!, top: 8),
            if (r.reportedName != null && r.reportedName!.toLowerCase() != r.name.text.trim().toLowerCase())
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Text(
                  'Printed on the report as "${r.reportedName}"',
                  style: TextStyle(color: Colors.grey.shade700, fontSize: 12),
                ),
              ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          CircularProgressIndicator(),
          SizedBox(height: 12),
          Text('Reading the report…'),
        ]),
      );
    }
    if (_error != null) {
      return Center(
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Text(_error!, textAlign: TextAlign.center),
          TextButton(onPressed: _load, child: const Text('Retry')),
        ]),
      );
    }
    final outCount = _rows.where((r) => r.status?.isOut ?? false).length;
    return Form(
      key: _formKey,
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text(_reportName, style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 4),
          Text(
            'Check each value against the paper report before saving. '
            'Fix anything read wrongly and remove rows you do not want to keep.',
            style: TextStyle(color: Colors.grey.shade700),
          ),
          if (_notice != null) _warning(_notice!),
          if (_alreadySaved > 0) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Colors.orange.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(
                '$_alreadySaved value(s) from this report are already saved. '
                'Saving again adds them a second time.',
                style: TextStyle(color: Colors.orange.shade900),
              ),
            ),
          ],
          const SizedBox(height: 12),
          Wrap(
            spacing: 12,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              OutlinedButton.icon(
                onPressed: _saving ? null : _pickDate,
                icon: const Icon(Icons.event_outlined),
                label: Text('Test date: ${longDate(_date)}'),
              ),
              Text('${_rows.length} value(s) · $outCount out of range'),
            ],
          ),
          const SizedBox(height: 12),
          if (_rows.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text('No values were found in this report. You can add them by hand.'),
              ),
            ),
          for (var i = 0; i < _rows.length; i++) _rowCard(i),
          const SizedBox(height: 8),
          Wrap(
            spacing: 12,
            runSpacing: 8,
            children: [
              OutlinedButton.icon(
                onPressed: _saving ? null : () => setState(() => _rows.add(_ReviewRow())),
                icon: const Icon(Icons.add),
                label: const Text('Add a value'),
              ),
              FilledButton.icon(
                onPressed: _saving || _rows.isEmpty ? null : _save,
                icon: _saving
                    ? const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                      )
                    : const Icon(Icons.check),
                label: Text(_saving ? 'Saving…' : 'Save ${_rows.length} value(s)'),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
