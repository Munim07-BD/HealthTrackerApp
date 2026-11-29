import 'package:material_ui/material_ui.dart';
import 'services/api_service.dart';

class PatientDataPage extends StatefulWidget {
  final String mode;
  const PatientDataPage({super.key, required this.mode});
  @override
  State<PatientDataPage> createState() => _PatientDataPageState();
}

class _PatientDataPageState extends State<PatientDataPage> {
  late Future<Map<String, dynamic>> data;
  @override
  void initState() { super.initState(); reload(); }
  void reload() { data = ApiService.patientRequest(widget.mode == 'profile' ? 'me' : widget.mode == 'history' ? 'history' : 'results'); }
  void refresh() => setState(reload);
  Future<void> edit(Map<String, dynamic> initial, {bool profile = false}) async {
    final keys = profile ? ['full_name', 'email', 'phone', 'date_of_birth'] : ['test_name', 'value', 'unit', 'test_date'];
    final controllers = {for (final key in keys) key: TextEditingController(text: initial[key]?.toString() ?? '')};
    final saved = await showDialog<bool>(context: context, builder: (ctx) => AlertDialog(
      title: Text(profile ? 'Edit profile' : 'Confirm test result'),
      content: SingleChildScrollView(child: Column(mainAxisSize: MainAxisSize.min, children: [
        if (initial['source'] != null) Text('Check against report: ${initial['source']}'),
        for (final key in keys) TextField(controller: controllers[key], decoration: InputDecoration(labelText: key.replaceAll('_', ' '), hintText: key.endsWith('date') || key == 'date_of_birth' ? 'YYYY-MM-DD' : null)),
      ])),
      actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')), ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save'))],
    ));
    final body = <String, dynamic>{for (final key in keys) key: controllers[key]!.text.trim()};
    for (final controller in controllers.values) { controller.dispose(); }
    if (saved != true || !mounted) return;
    try {
      if (profile) {
        for (final key in ['email', 'phone', 'date_of_birth']) { if (body[key] == '') body[key] = null; }
        await ApiService.patientRequest('profile', method: 'PUT', body: body);
      } else {
        body['value'] = double.parse(body['value'] as String);
        if (initial['report_id'] != null) body['report_id'] = initial['report_id'];
        await ApiService.patientRequest('results', method: 'POST', body: body);
      }
      if (mounted) refresh();
    } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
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
    } catch (e) { if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e'))); }
  }
  @override
  Widget build(BuildContext context) => FutureBuilder<Map<String, dynamic>>(future: data, builder: (context, snapshot) {
    if (snapshot.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
    if (snapshot.hasError) return Center(child: Column(mainAxisSize: MainAxisSize.min, children: [Text('${snapshot.error}'), TextButton(onPressed: refresh, child: const Text('Retry'))]));
    final result = snapshot.data!;
    if (widget.mode == 'profile') {
      final patient = Map<String, dynamic>.from(result['patient'] as Map);
      return ListView(padding: const EdgeInsets.all(20), children: [for (final key in ['patient_code','full_name','email','phone','date_of_birth']) ListTile(title: Text(key.replaceAll('_', ' ')), subtitle: Text('${patient[key] ?? "Not provided"}')), ElevatedButton(onPressed: () => edit(patient, profile: true), child: const Text('Edit profile'))]);
    }
    if (widget.mode == 'history') return ListView(padding: const EdgeInsets.all(20), children: [TextButton(onPressed: refresh, child: const Text('Refresh')), for (final event in result['events'] as List) Card(child: ListTile(title: Text('${event['kind']}: ${event['title'] ?? ""}'), subtitle: Text('${event['date'] ?? ""}'))), if ((result['events'] as List).isEmpty) const Text('No medical history yet.')]);
    final groups = <String, List<dynamic>>{};
    for (final r in result['results'] as List) { groups.putIfAbsent('${r['test_name']} (${r['unit']})', () => []).add(r); }
    return ListView(padding: const EdgeInsets.all(20), children: [Wrap(spacing: 8, children: [ElevatedButton(onPressed: () => edit({}), child: const Text('Add result')), ElevatedButton(onPressed: extract, child: const Text('Extract PDF')), TextButton(onPressed: refresh, child: const Text('Refresh'))]), const Text('Verify all values against original reports. Changes are descriptive, not medical advice.'), if (groups.isEmpty) const Text('No confirmed test results yet.'), for (final entry in groups.entries) Card(child: Padding(padding: const EdgeInsets.all(16), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(entry.key, style: Theme.of(context).textTheme.titleLarge), if (entry.value.length > 1) Text('Change: ${((entry.value.last['value'] as num) - (entry.value.first['value'] as num)).toStringAsFixed(2)}'), SizedBox(height: 130, width: double.infinity, child: CustomPaint(painter: ResultPlot(entry.value.map((r) => (r['value'] as num).toDouble()).toList()))), for (final r in entry.value) Text('${r['test_date']}: ${r['value']} ${r['unit']}')])))]);
  });
}
class ResultPlot extends CustomPainter {
  final List<double> values;
  ResultPlot(this.values);
  @override
  void paint(Canvas canvas, Size size) {
    if (values.isEmpty) return;
    final min = values.reduce((a,b) => a < b ? a : b);
    final max = values.reduce((a,b) => a > b ? a : b);
    final paint = Paint()..color = Colors.teal..strokeWidth = 2;
    Offset? previous;
    for (var i=0; i<values.length; i++) {
      final point = Offset(8 + (size.width-16) * (values.length == 1 ? 0.5 : i/(values.length-1)), 8 + (size.height-16) * (max == min ? 0.5 : (max-values[i])/(max-min)));
      if (previous != null) canvas.drawLine(previous, point, paint);
      canvas.drawCircle(point, 4, paint); previous = point;
    }
  }
  @override
  bool shouldRepaint(covariant ResultPlot oldDelegate) => true;
}
