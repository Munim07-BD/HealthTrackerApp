import 'package:material_ui/material_ui.dart';
import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/features/patient/presentation/widgets/result_plot.dart';

class PatientDataPage extends StatefulWidget {
  final String mode;
  const PatientDataPage({super.key, required this.mode});
  @override
  State<PatientDataPage> createState() => _PatientDataPageState();
}

class _PatientDataPageState extends State<PatientDataPage> {
  late Future<Map<String, dynamic>> data;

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
  ];

  @override
  void initState() { super.initState(); reload(); }
  void reload() { data = ApiService.patientRequest(widget.mode == 'profile' ? 'me' : widget.mode == 'history' ? 'history' : 'results'); }
  void refresh() => setState(reload);

  void _showError(Object e) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text('$e'.replaceFirst('Exception: ', '')),
      backgroundColor: Colors.red.shade700,
    ));
  }

  Future<void> edit(Map<String, dynamic> initial, {bool profile = false}) async {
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
            if (initial['report_id'] != null) body['report_id'] = initial['report_id'];
            await ApiService.patientRequest('results', method: 'POST', body: body);
          }
        },
      ),
    );
    if (values == null || !mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(profile ? 'Profile updated.' : 'Result saved.'),
      backgroundColor: Colors.teal,
    ));
    refresh();
  }

  Future<void> extract() async {
    try {
      final patient = await ApiService.getSavedPatient();
      final id = int.parse('${patient?['id'] ?? patient?['patient_id']}');
      final reports = (await ApiService.getPatientReports(id)).where((r) => r['file_type'] == 'application/pdf').toList();
      if (!mounted) return;
      final report = await showDialog<Map<String, dynamic>>(context: context, builder: (ctx) => SimpleDialog(title: const Text('Select text-based PDF'), children: [for (final r in reports) SimpleDialogOption(onPressed: () => Navigator.pop(ctx, r), child: Text('${r['original_filename']}')), if (reports.isEmpty) const Padding(padding: EdgeInsets.all(16), child: Text('No PDF reports available.'))]));
      if (report == null || !mounted) return;
      final result = await ApiService.patientRequest('reports/${report['id']}/extract');
      if (!mounted) return;
      final candidates = (result['candidates'] as List).cast<Map<String, dynamic>>();
      final candidate = await showDialog<Map<String, dynamic>>(context: context, builder: (ctx) => SimpleDialog(title: const Text('Review extracted values'), children: [for (final c in candidates) SimpleDialogOption(onPressed: () => Navigator.pop(ctx, c), child: Text('${c['source']} (page ${c['page']})')), if (candidates.isEmpty) const Padding(padding: EdgeInsets.all(16), child: Text('No supported values found. Enter results manually.'))]));
      if (candidate != null && mounted) await edit({...candidate, 'report_id': report['id']});
    } catch (e) { _showError(e); }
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
      FilledButton.icon(
        onPressed: () => edit(patient, profile: true),
        icon: const Icon(Icons.edit_outlined),
        label: const Text('Edit profile'),
      ),
    ]);
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, dynamic>>(future: data, builder: (context, snapshot) {
    if (snapshot.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
    if (snapshot.hasError) return Center(child: Column(mainAxisSize: MainAxisSize.min, children: [Text('${snapshot.error}'.replaceFirst('Exception: ', '')), TextButton(onPressed: refresh, child: const Text('Retry'))]));
    final result = snapshot.data!;
    if (widget.mode == 'profile') return _profile(Map<String, dynamic>.from(result['patient'] as Map));
    if (widget.mode == 'history') return ListView(padding: const EdgeInsets.all(20), children: [TextButton(onPressed: refresh, child: const Text('Refresh')), for (final event in result['events'] as List) Card(child: ListTile(title: Text('${event['kind']}: ${event['title'] ?? ""}'), subtitle: Text('${event['date'] ?? ""}'))), if ((result['events'] as List).isEmpty) const Text('No medical history yet.')]);
    final groups = <String, List<dynamic>>{};
    for (final r in result['results'] as List) { groups.putIfAbsent('${r['test_name']} (${r['unit']})', () => []).add(r); }
    return ListView(padding: const EdgeInsets.all(20), children: [Wrap(spacing: 8, children: [ElevatedButton(onPressed: () => edit({}), child: const Text('Add result')), ElevatedButton(onPressed: extract, child: const Text('Extract PDF')), TextButton(onPressed: refresh, child: const Text('Refresh'))]), const Text('Verify all values against original reports. Changes are descriptive, not medical advice.'), if (groups.isEmpty) const Text('No confirmed test results yet.'), for (final entry in groups.entries) Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(entry.key, style: Theme.of(context).textTheme.titleLarge), if (entry.value.length > 1) Text('Change: ${((entry.value.last['value'] as num) - (entry.value.first['value'] as num)).toStringAsFixed(2)}'), SizedBox(height: 130, width: double.infinity, child: CustomPaint(painter: ResultPlot(entry.value.map((r) => (r['value'] as num).toDouble()).toList()))), for (final r in entry.value) Text('${r['test_date']}: ${r['value']} ${r['unit']}')])))]);
  });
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
        return double.tryParse(value) == null ? 'Enter a number, e.g. 5.4' : null;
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
