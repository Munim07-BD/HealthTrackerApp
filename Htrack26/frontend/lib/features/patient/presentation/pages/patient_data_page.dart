import 'dart:typed_data';

import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/services/report_file_opener/report_file_opener.dart';
import 'package:htrack26/shared/widgets/account_widgets.dart';
import 'package:htrack26/shared/widgets/lab_widgets.dart';

class PatientDataPage extends StatefulWidget {
  final String mode;
  final int? reportId;

  const PatientDataPage({super.key, required this.mode, this.reportId});
  @override
  State<PatientDataPage> createState() => _PatientDataPageState();
}

class _PatientDataPageState extends State<PatientDataPage> {
  late Future<Map<String, dynamic>> data;
  bool _extracting = false;

  static const _profileFields = [
    _FieldSpec('full_name', 'Full name', Icons.person_outline, required: true, minLength: 2),
    _FieldSpec('email', 'Email address (optional)', Icons.email_outlined, kind: _FieldKind.email),
    _FieldSpec('phone', 'Phone number (optional)', Icons.phone_outlined, kind: _FieldKind.phone),
    _FieldSpec('date_of_birth', 'Date of birth (optional)', Icons.cake_outlined, kind: _FieldKind.date),
  ];

  static const _resultFields = [
    _FieldSpec('test_name', 'Test name', Icons.science_outlined, required: true),
    _FieldSpec('value', 'Value', Icons.numbers, required: true, kind: _FieldKind.number),
    _FieldSpec('unit', 'Unit (e.g. mg/dL)', Icons.straighten, required: true),
    _FieldSpec('test_date', 'Test date', Icons.event_outlined, required: true, kind: _FieldKind.date),
    _FieldSpec('reference_low', 'Lab reference minimum (optional)', Icons.arrow_downward, kind: _FieldKind.number),
    _FieldSpec('reference_high', 'Lab reference maximum (optional)', Icons.arrow_upward, kind: _FieldKind.number),
  ];

  @override
  void initState() {
    super.initState();
    reload();
    _openLinkedReport();
  }

  @override
  void didUpdateWidget(covariant PatientDataPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.reportId != oldWidget.reportId) _openLinkedReport();
  }

  void _openLinkedReport() {
    final reportId = widget.reportId;
    if (reportId == null) return;
    // Values read from a report are checked on the review page.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.go('/reports/$reportId/review');
    });
  }
  void reload() { data = ApiService.patientRequest(widget.mode == 'profile' ? 'me' : widget.mode == 'history' ? 'history' : 'results'); }
  void refresh() => setState(reload);

  void _showError(Object e) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text('$e'.replaceFirst('Exception: ', '')),
      backgroundColor: Colors.red.shade700,
    ));
  }

  Future<bool> edit(Map<String, dynamic> initial, {bool profile = false}) async {
    final values = await showDialog<Map<String, String>>(
      context: context,
      builder: (_) => _EditDialog(
        title: profile ? 'Edit profile' : 'Confirm test result',
        note: initial['source'] != null ? 'Check against report: ${initial['source']}' : null,
        fields: profile ? _profileFields : _resultFields,
        initial: initial,
        onSave: (body) async {
          if (profile) {
            final response = await ApiService.patientRequest('profile', method: 'PUT', body: body);
            if (response['patient'] is Map) {
              await ApiService.updateSavedPatient(Map<String, dynamic>.from(response['patient'] as Map));
            }
          } else {
            body['value'] = double.parse('${body['value']}');
            for (final key in ['reference_low', 'reference_high']) {
              if (body[key] != null) body[key] = double.parse('${body[key]}');
            }
            if (initial['report_id'] != null) body['report_id'] = initial['report_id'];
            await ApiService.patientRequest('results', method: 'POST', body: body);
          }
        },
      ),
    );
    if (values == null || !mounted) return false;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(profile ? 'Profile updated.' : 'Result saved.'),
      backgroundColor: Colors.teal,
    ));
    refresh();
    return true;
  }

  Future<void> _deleteTrend(String testName, String unit, int count) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('Delete $testName ($unit)?'),
        content: Text(
          'This permanently deletes all $count saved $testName result(s) and their graph. '
          'Your uploaded report files are not affected.',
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
    try {
      final response = await ApiService.patientRequest(
        'results',
        method: 'DELETE',
        query: {'test_name': testName, 'unit': unit},
      );
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('${response['message'] ?? 'Deleted.'}'),
        backgroundColor: Colors.teal,
      ));
      refresh();
    } catch (e) {
      _showError(e);
    }
  }

  Future<int?> _chooseReport() async {
    final patient = await ApiService.getSavedPatient();
    final id = int.parse('${patient?['id'] ?? patient?['patient_id']}');
    final reports = await ApiService.getPatientReports(id);
    if (!mounted) return null;
    return showDialog<int>(
      context: context,
      builder: (context) => SimpleDialog(
        title: const Text('Select a saved report'),
        children: [
          for (final report in reports)
            SimpleDialogOption(
              onPressed: () => Navigator.pop(context, report['id']),
              child: Text('${report['original_filename']}'),
            ),
          if (reports.isEmpty)
            const Padding(padding: EdgeInsets.all(16), child: Text('Upload a PDF or image on Medical Reports first.')),
        ],
      ),
    );
  }

  Future<void> extract({int? reportId}) async {
    if (_extracting) return;
    setState(() => _extracting = true);
    try {
      final id = reportId ?? await _chooseReport();
      if (id == null || !mounted) return;
      context.go('/reports/$id/review');
    } catch (e) {
      _showError(e);
    } finally {
      if (mounted) setState(() => _extracting = false);
    }
  }

  Widget _alert(Map<String, dynamic> alert) {
    final specialty = alert['specialty'] as String;
    final doctors = alert['doctors'] as List;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(Icons.trending_up, color: Colors.orange.shade800),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    '${alert['title'] ?? 'Possible trend in ${alert['test_name']}'}',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text('Detected: ${alert['label']}', style: TextStyle(color: Colors.grey.shade700)),
            for (final rule in alert['rules'] as List) Text('${rule['rule']}: ${rule['detail']}'),
            const SizedBox(height: 8),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: Colors.orange.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text(
                'Possible trend, consult a doctor. ${alert['advice'] ?? 'This is not a diagnosis.'}',
                style: TextStyle(color: Colors.orange.shade900, fontWeight: FontWeight.w600),
              ),
            ),
            const SizedBox(height: 8),
            Text('Suggested specialty: $specialty'),
            for (final doctor in doctors) Text('${doctor['full_name']}'),
            if (doctors.isEmpty) const Text('No verified doctors in this specialty are listed yet.'),
            Wrap(
              spacing: 8,
              children: [
                TextButton.icon(
                  onPressed: () => context.go(Uri(
                    path: '/trends/test',
                    queryParameters: {'name': '${alert['test_name']}', if (alert['unit'] != null) 'unit': '${alert['unit']}'},
                  ).toString()),
                  icon: const Icon(Icons.show_chart),
                  label: const Text('View the trend'),
                ),
                TextButton(
                  onPressed: () => context.go(Uri(path: '/sharing', queryParameters: {'specialty': specialty}).toString()),
                  child: Text('Find a $specialty doctor'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _profile(Map<String, dynamic> patient) {
    const labels = {
      'patient_code': 'Patient ID',
      'full_name': 'Full name',
      'email': 'Email',
      'phone': 'Phone',
      'date_of_birth': 'Date of birth',
    };
    return ListView(padding: const EdgeInsets.all(20), children: [
      Card(
        color: Colors.white,
        elevation: 0,
        child: Column(children: [
          for (final entry in labels.entries)
            ListTile(
              title: Text(entry.value),
              subtitle: Text(
                '${patient[entry.key] ?? 'Not provided'}',
                style: entry.key == 'patient_code'
                    ? const TextStyle(fontWeight: FontWeight.bold, color: Colors.teal, letterSpacing: 1)
                    : null,
              ),
            ),
        ]),
      ),
      const SizedBox(height: 16),
      Wrap(
        spacing: 12,
        runSpacing: 8,
        children: [
          FilledButton.icon(
            onPressed: () => edit(patient, profile: true),
            icon: const Icon(Icons.edit_outlined),
            label: const Text('Edit profile'),
          ),
          const ChangePasswordButton(role: ApiService.rolePatient),
        ],
      ),
      const SizedBox(height: 24),
      Text('Privacy', style: Theme.of(context).textTheme.titleLarge),
      const SizedBox(height: 8),
      Card(
        color: Colors.white,
        elevation: 0,
        child: Column(children: [
          const ListTile(
            leading: Icon(Icons.lock_outline, color: Colors.teal),
            title: Text('Your data is yours'),
            subtitle: Text(
              'Doctors only see the tests you share with them, for as long as you choose. '
              'Every time a doctor opens your data it is recorded in your access log.',
            ),
          ),
          ListTile(
            leading: const Icon(Icons.share_outlined),
            title: const Text('Doctor Access'),
            subtitle: const Text('Choose which doctors see which tests, and see who looked.'),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => context.go('/sharing'),
          ),
        ]),
      ),
      const SizedBox(height: 24),
      Text('Delete account', style: Theme.of(context).textTheme.titleLarge),
      const SizedBox(height: 8),
      Text(
        'Permanently delete your account, reports and every saved value. This cannot be undone.',
        style: TextStyle(color: Colors.grey.shade700),
      ),
      const SizedBox(height: 8),
      Align(
        alignment: Alignment.centerLeft,
        child: OutlinedButton.icon(
          style: OutlinedButton.styleFrom(foregroundColor: Colors.red.shade700),
          onPressed: () => showDeleteAccountDialog(context),
          icon: const Icon(Icons.delete_forever_outlined),
          label: const Text('Delete my account'),
        ),
      ),
    ]);
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, dynamic>>(future: data, builder: (context, snapshot) {
    if (snapshot.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
    if (snapshot.hasError) return Center(child: Column(mainAxisSize: MainAxisSize.min, children: [Text('${snapshot.error}'.replaceFirst('Exception: ', '')), TextButton(onPressed: refresh, child: const Text('Retry'))]));
    final result = snapshot.data!;
    if (widget.mode == 'profile') return _profile(Map<String, dynamic>.from(result['patient'] as Map));
    if (widget.mode == 'history') return _history(List<Map<String, dynamic>>.from((result['events'] as List).map((e) => Map<String, dynamic>.from(e as Map))));
    final series = LabSeries.group(
      (result['results'] as List).map((r) => Map<String, dynamic>.from(r as Map)),
    );
    final alerts = List<Map<String, dynamic>>.from(result['alerts'] as List? ?? []);
    final outCount = series.where((x) => x.latest.status.isOut).length;
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            ElevatedButton(onPressed: () => edit({}), child: const Text('Add result')),
            ElevatedButton(
              onPressed: _extracting ? null : () => extract(),
              child: Text(_extracting ? 'Opening report…' : 'Extract report'),
            ),
            TextButton(onPressed: refresh, child: const Text('Refresh')),
          ],
        ),
        const SizedBox(height: 8),
        const Text('Verify values and reference limits against the lab report. Alerts describe changes in your saved results.'),
        if (series.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text(
            '${series.length} test(s) tracked · $outCount with the latest value out of range',
            style: TextStyle(color: Colors.grey.shade700),
          ),
        ],
        if (alerts.isNotEmpty) ...[
          const SizedBox(height: 12),
          Text('Trend alerts', style: Theme.of(context).textTheme.titleLarge),
          for (final alert in alerts) _alert(alert),
        ],
        const SizedBox(height: 12),
        if (series.isEmpty) const Text('No confirmed test results yet.'),
        for (final s in series) _seriesCard(s),
      ],
    );
  });

  late final Future<int> _patientId = ApiService.currentPatientId();

  Widget _history(List<Map<String, dynamic>> events) {
    return ListView(padding: const EdgeInsets.all(20), children: [
      Align(alignment: Alignment.centerLeft, child: TextButton(onPressed: refresh, child: const Text('Refresh'))),
      for (final event in events)
        if (event['kind'] == 'Report')
          _HistoryReportCard(event: event, patientId: _patientId)
        else
          Card(child: ListTile(title: Text('${event['kind']}: ${event['title'] ?? ""}'), subtitle: Text('${event['date'] ?? ""}'))),
      if (events.isEmpty) const Text('No medical history yet.'),
    ]);
  }

  Widget _seriesCard(LabSeries s) {
    final latest = s.latest;
    final previous = s.previous;
    final theme = Theme.of(context);
    void open() => context.go(Uri(path: '/trends/test', queryParameters: {'name': s.name, 'unit': s.unit}).toString());
    return Card(
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: open,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 8, 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(child: Text('${s.name} (${s.unit})', style: theme.textTheme.titleLarge)),
                  RangeChip(latest.status),
                  IconButton(
                    tooltip: 'Delete this trend',
                    icon: Icon(Icons.delete_outline, color: Colors.red.shade700),
                    onPressed: () => _deleteTrend(s.name, s.unit, s.readings.length),
                  ),
                ],
              ),
              Row(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text.rich(TextSpan(children: [
                          TextSpan(
                            text: fmtNum(latest.value),
                            style: theme.textTheme.headlineSmall?.copyWith(
                              fontWeight: FontWeight.bold,
                              color: latest.status == RangeStatus.unknown ? null : latest.status.color,
                            ),
                          ),
                          TextSpan(text: ' ${s.unit}'),
                        ])),
                        Text(
                          [
                            longDate(latest.date),
                            'normal ${rangeText(latest.low, latest.high)}',
                            if (previous != null)
                              'change ${latest.value >= previous.value ? '+' : ''}${fmtNum(latest.value - previous.value)}',
                            '${s.readings.length} reading(s)',
                          ].join(' · '),
                          style: TextStyle(color: Colors.grey.shade700, fontSize: 13),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Padding(
                padding: const EdgeInsets.only(right: 8),
                child: SizedBox(height: 180, child: LabChart(series: s)),
              ),
              Align(
                alignment: Alignment.centerRight,
                child: TextButton(onPressed: open, child: const Text('All readings')),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// A medical report in the history list. An uploaded image is shown as a
/// picture (tap to see it full size); a PDF shows its name and opens on tap.
class _HistoryReportCard extends StatefulWidget {
  final Map<String, dynamic> event;
  final Future<int> patientId;

  const _HistoryReportCard({required this.event, required this.patientId});

  @override
  State<_HistoryReportCard> createState() => _HistoryReportCardState();
}

class _HistoryReportCardState extends State<_HistoryReportCard> {
  // The backend only accepts .pdf, .jpg, .jpeg and .png and checks the type
  // against the extension, so the file name says whether it is an image.
  static const _imageTypes = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg'};

  late final String _name = '${widget.event['title'] ?? 'report'}';
  late final String? _imageType = _imageTypes[_name.split('.').last.toLowerCase()];
  late final Future<Uint8List>? _image = _imageType == null ? null : _load();

  Future<Uint8List> _load() async => ApiService.getPatientReportFile(
        patientId: await widget.patientId,
        reportId: int.parse('${widget.event['id']}'),
      );

  String get _date => '${widget.event['date'] ?? ''}';

  Future<void> _openPdf() async {
    try {
      await openReportFile(fileName: _name, mimeType: 'application/pdf', loadBytes: _load);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('Could not open report: ${'$e'.replaceFirst('Exception: ', '')}'),
        backgroundColor: Colors.red.shade700,
      ));
    }
  }

  void _showFullSize(Uint8List bytes) {
    showDialog<void>(
      context: context,
      builder: (ctx) => Dialog(
        insetPadding: const EdgeInsets.all(16),
        child: Stack(children: [
          InteractiveViewer(maxScale: 5, child: Center(child: Image.memory(bytes, fit: BoxFit.contain))),
          Positioned(
            top: 4,
            right: 4,
            child: IconButton.filledTonal(
              tooltip: 'Close',
              icon: const Icon(Icons.close),
              onPressed: () => Navigator.pop(ctx),
            ),
          ),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final image = _image;
    if (image == null) {
      return Card(
        child: ListTile(
          leading: const Icon(Icons.picture_as_pdf),
          title: Text('Report: $_name'),
          subtitle: Text(_date),
          onTap: _openPdf,
        ),
      );
    }
    return Card(
      clipBehavior: Clip.antiAlias,
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        ListTile(leading: const Icon(Icons.image_outlined), title: const Text('Medical report'), subtitle: Text(_date)),
        FutureBuilder<Uint8List>(
          future: image,
          builder: (context, snapshot) {
            if (snapshot.connectionState != ConnectionState.done) {
              return const SizedBox(height: 220, child: Center(child: CircularProgressIndicator()));
            }
            final bytes = snapshot.data;
            if (snapshot.hasError || bytes == null) {
              return Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                child: Text('Could not load this image.', style: TextStyle(color: Colors.red.shade700)),
              );
            }
            return InkWell(
              onTap: () => _showFullSize(bytes),
              child: Container(
                height: 320,
                color: Colors.grey.shade100,
                child: Image.memory(
                  bytes,
                  fit: BoxFit.contain,
                  semanticLabel: 'Uploaded medical report',
                  errorBuilder: (_, _, _) => const Center(child: Text('This image could not be shown.')),
                ),
              ),
            );
          },
        ),
      ]),
    );
  }
}

enum _FieldKind { text, email, phone, number, date }

class _FieldSpec {
  final String key;
  final String label;
  final IconData icon;
  final _FieldKind kind;
  final bool required;
  final int minLength;

  const _FieldSpec(
    this.key,
    this.label,
    this.icon, {
    this.kind = _FieldKind.text,
    this.required = false,
    this.minLength = 1,
  });
}

/// A form dialog that owns (and disposes) its controllers, validates input,
/// uses a date picker for dates, and shows server errors without closing.
/// Pops with the saved values once [onSave] succeeds.
class _EditDialog extends StatefulWidget {
  final String title;
  final String? note;
  final List<_FieldSpec> fields;
  final Map<String, dynamic> initial;
  final Future<void> Function(Map<String, dynamic> body) onSave;

  const _EditDialog({
    required this.title,
    required this.note,
    required this.fields,
    required this.initial,
    required this.onSave,
  });

  @override
  State<_EditDialog> createState() => _EditDialogState();
}

class _EditDialogState extends State<_EditDialog> {
  final _formKey = GlobalKey<FormState>();
  late final Map<String, TextEditingController> _controllers = {
    for (final f in widget.fields)
      f.key: TextEditingController(text: _initialText(widget.initial[f.key])),
  };
  bool _saving = false;
  String? _error;

  static String _initialText(Object? value) =>
      value == null || '$value' == 'null' ? '' : '$value';

  @override
  void dispose() {
    for (final c in _controllers.values) {
      c.dispose();
    }
    super.dispose();
  }

  static String _isoDate(DateTime d) =>
      '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

  Future<void> _pickDate(_FieldSpec field) async {
    final controller = _controllers[field.key]!;
    final now = DateTime.now();
    final picked = await showDatePicker(
      context: context,
      initialDate: DateTime.tryParse(controller.text) ??
          (field.key == 'date_of_birth' ? DateTime(now.year - 30) : now),
      firstDate: DateTime(1900),
      lastDate: now,
    );
    if (picked != null) setState(() => controller.text = _isoDate(picked));
  }

  String? _validate(_FieldSpec field, String? raw) {
    final value = raw?.trim() ?? '';
    if (value.isEmpty) return field.required ? '${field.label} is required.' : null;
    if (value.length < field.minLength) {
      return '${field.label} must be at least ${field.minLength} characters.';
    }
    switch (field.kind) {
      case _FieldKind.email:
        return RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(value)
            ? null
            : 'Enter a valid email address.';
      case _FieldKind.number:
        return double.tryParse(value)?.isFinite == true ? null : 'Enter a finite number, e.g. 5.4';
      case _FieldKind.date:
        return DateTime.tryParse(value) == null ? 'Pick a date.' : null;
      default:
        return null;
    }
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    final body = <String, dynamic>{
      for (final f in widget.fields)
        f.key: _controllers[f.key]!.text.trim().isEmpty ? null : _controllers[f.key]!.text.trim(),
    };
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await widget.onSave(body);
      if (mounted) {
        Navigator.pop(context, {for (final e in body.entries) e.key: '${e.value ?? ''}'});
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _saving = false;
          _error = '$e'.replaceFirst('Exception: ', '');
        });
      }
    }
  }

  Widget _field(_FieldSpec f) {
    final controller = _controllers[f.key]!;
    final isDate = f.kind == _FieldKind.date;
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: TextFormField(
        controller: controller,
        enabled: !_saving,
        readOnly: isDate,
        onTap: isDate ? () => _pickDate(f) : null,
        keyboardType: switch (f.kind) {
          _FieldKind.email => TextInputType.emailAddress,
          _FieldKind.phone => TextInputType.phone,
          _FieldKind.number => const TextInputType.numberWithOptions(decimal: true),
          _ => TextInputType.text,
        },
        validator: (v) => _validate(f, v),
        decoration: InputDecoration(
          labelText: f.label,
          prefixIcon: Icon(f.icon),
          border: const OutlineInputBorder(),
          suffixIcon: isDate && !f.required && controller.text.isNotEmpty
              ? IconButton(
                  tooltip: 'Clear',
                  icon: const Icon(Icons.clear),
                  onPressed: () => setState(controller.clear),
                )
              : isDate
                  ? const Icon(Icons.calendar_month_outlined)
                  : null,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.title),
      content: SizedBox(
        width: 420,
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (widget.note != null) ...[
                  Text(widget.note!),
                  const SizedBox(height: 12),
                ],
                for (final f in widget.fields) _field(f),
                if (_error != null)
                  Text(_error!, style: TextStyle(color: Colors.red.shade700)),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: _saving ? null : _save,
          child: _saving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                )
              : const Text('Save'),
        ),
      ],
    );
  }
}
