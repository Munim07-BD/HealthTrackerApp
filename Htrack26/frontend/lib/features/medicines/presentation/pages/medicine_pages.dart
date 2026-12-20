import 'dart:async';

import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';

/// Routes for the medicine catalog, for patients or (verified) doctors.
String medicinesRoute({required bool doctor}) => doctor ? '/doctor/medicines' : '/medicines';
String medicineProductRoute(int id, {required bool doctor}) =>
    '${medicinesRoute(doctor: doctor)}/product/$id';
String medicineGenericRoute(int id, {required bool doctor}) =>
    '${medicinesRoute(doctor: doctor)}/generic/$id';

const String _catalogNote =
    'Information from the BD Medicines dataset (brand, generic, strength, price, manufacturer '
    'and prescribing information), stored on this computer. It is for reference only and is '
    'not medical advice. Follow your doctor\'s prescription.';

/// Monograph sections in reading order, with headings.
const List<(String, String)> _sections = [
  ('indications', 'Indications'),
  ('dosage', 'Dosage'),
  ('administration', 'How to take'),
  ('side_effects', 'Side effects'),
  ('contraindications', 'Contraindications'),
  ('precautions', 'Precautions'),
  ('pregnancy_and_lactation', 'Pregnancy & breastfeeding'),
  ('interactions', 'Interactions'),
  ('pediatric_use', 'Use in children'),
  ('overdose', 'Overdose'),
  ('duration_of_treatment', 'Duration of treatment'),
  ('reconstitution', 'Reconstitution'),
  ('storage', 'Storage'),
  ('pharmacology', 'Pharmacology'),
  ('therapeutic_class', 'Therapeutic class'),
];

int? _int(dynamic value) => value is int ? value : int.tryParse('${value ?? ''}');

String _text(dynamic value) => value?.toString().trim() ?? '';

/// One product row: name, form, strength, generic, maker and price.
class MedicineProductTile extends StatelessWidget {
  const MedicineProductTile({super.key, required this.product, required this.doctor, this.dense = false});

  final Map<String, dynamic> product;
  final bool doctor;
  final bool dense;

  @override
  Widget build(BuildContext context) {
    final id = _int(product['brand_id']);
    final details = [
      [_text(product['dosage_form']), _text(product['strength'])].where((s) => s.isNotEmpty).join(' • '),
      _text(product['generic_name']),
      _text(product['manufacturer']),
      _text(product['price']),
    ].where((s) => s.isNotEmpty).toList();
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ListTile(
        dense: dense,
        leading: Icon(
          _text(product['type']) == 'herbal' ? Icons.eco_outlined : Icons.medication_outlined,
          color: Colors.teal,
        ),
        title: Text(_text(product['name']), style: const TextStyle(fontWeight: FontWeight.bold)),
        subtitle: Text(details.join('\n')),
        isThreeLine: details.length > 1,
        trailing: id == null ? null : const Icon(Icons.chevron_right),
        onTap: id == null ? null : () => context.go(medicineProductRoute(id, doctor: doctor)),
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.body, this.initiallyExpanded = false});

  final String title;
  final String body;
  final bool initiallyExpanded;

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: ExpansionTile(
        initiallyExpanded: initiallyExpanded,
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
        childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [SelectableText(body)],
      ),
    );
  }
}

List<Widget> _monograph(Map<String, dynamic> sections) {
  final widgets = <Widget>[];
  for (final (key, title) in _sections) {
    final body = _text(sections[key]);
    if (body.isNotEmpty) {
      widgets.add(_Section(title: title, body: body, initiallyExpanded: key == 'indications'));
    }
  }
  return widgets;
}

Widget _note() => Padding(
      padding: const EdgeInsets.only(top: 16),
      child: Text(_catalogNote, style: TextStyle(color: Colors.grey.shade700, fontSize: 12)),
    );

Widget _heading(String text) => Padding(
      padding: const EdgeInsets.only(top: 20, bottom: 8),
      child: Text(text, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
    );

/// Loads a JSON map and shows loading / error states around [builder].
class _Loader extends StatefulWidget {
  const _Loader({super.key, required this.load, required this.builder});

  final Future<Map<String, dynamic>> Function() load;
  final Widget Function(Map<String, dynamic> data) builder;

  @override
  State<_Loader> createState() => _LoaderState();
}

class _LoaderState extends State<_Loader> {
  late Future<Map<String, dynamic>> _future = widget.load();

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Map<String, dynamic>>(
      future: _future,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(snapshot.error.toString().replaceFirst('Exception: ', '')),
                const SizedBox(height: 12),
                ElevatedButton(
                  onPressed: () => setState(() => _future = widget.load()),
                  child: const Text('Retry'),
                ),
              ],
            ),
          );
        }
        return widget.builder(snapshot.data!);
      },
    );
  }
}

/// Search every brand and generic in the catalog.
class MedicineSearchPage extends StatefulWidget {
  const MedicineSearchPage({super.key, this.doctor = false, this.initialQuery = ''});

  final bool doctor;
  final String initialQuery;

  @override
  State<MedicineSearchPage> createState() => _MedicineSearchPageState();
}

class _MedicineSearchPageState extends State<MedicineSearchPage> {
  final _controller = TextEditingController();
  Timer? _debounce;
  Map<String, dynamic>? _overview;
  List<Map<String, dynamic>> _results = [];
  bool _searching = false;
  String? _error;
  String _query = '';

  @override
  void initState() {
    super.initState();
    if (widget.initialQuery.trim().length >= 2) {
      _controller.text = widget.initialQuery.trim();
      WidgetsBinding.instance.addPostFrameCallback((_) => _search(widget.initialQuery.trim()));
    }
    ApiService.getMedicineOverview(doctor: widget.doctor).then((value) {
      if (mounted) setState(() => _overview = value);
    }).catchError((_) {});
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _controller.dispose();
    super.dispose();
  }

  void _onChanged(String value) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), () => _search(value.trim()));
  }

  Future<void> _search(String query) async {
    if (query.length < 2) {
      setState(() {
        _results = [];
        _query = query;
        _error = null;
      });
      return;
    }
    setState(() {
      _searching = true;
      _error = null;
      _query = query;
    });
    try {
      final response = await ApiService.searchMedicines(query, doctor: widget.doctor);
      if (!mounted || query != _query) return;
      setState(() {
        _results = (response['results'] as List? ?? const [])
            .whereType<Map>()
            .map((e) => Map<String, dynamic>.from(e))
            .toList();
        _searching = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
        _searching = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final overview = _overview;
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Text('Medicines', style: TextStyle(fontSize: 23, fontWeight: FontWeight.bold)),
        const SizedBox(height: 6),
        Text(
          overview == null
              ? 'Search Bangladeshi medicines by brand or generic name.'
              : 'Search ${overview['products']} products (${overview['brand_names']} brands, '
                  '${overview['generics']} generics, ${overview['manufacturers']} manufacturers) '
                  'by brand or generic name.',
          style: TextStyle(color: Colors.grey.shade700),
        ),
        const SizedBox(height: 16),
        TextField(
          controller: _controller,
          autofocus: true,
          onChanged: _onChanged,
          onSubmitted: (value) => _search(value.trim()),
          decoration: InputDecoration(
            prefixIcon: const Icon(Icons.search),
            hintText: 'e.g. Napa, Paracetamol, Nexum',
            border: const OutlineInputBorder(),
            suffixIcon: _searching
                ? const Padding(
                    padding: EdgeInsets.all(12),
                    child: SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)),
                  )
                : null,
          ),
        ),
        const SizedBox(height: 16),
        if (_error != null) Text(_error!, style: const TextStyle(color: Colors.red)),
        if (_error == null && _query.length >= 2 && !_searching && _results.isEmpty)
          const Text('No medicines match this name.'),
        ..._results.map((product) => MedicineProductTile(product: product, doctor: widget.doctor)),
        _note(),
      ],
    );
  }
}

/// One product with its generic's prescribing information and alternatives.
class MedicineDetailPage extends StatelessWidget {
  const MedicineDetailPage({super.key, required this.brandId, this.doctor = false});

  final int brandId;
  final bool doctor;

  @override
  Widget build(BuildContext context) {
    return _Loader(
      key: ValueKey('product-$brandId'),
      load: () => ApiService.getMedicine(brandId, doctor: doctor),
      builder: (data) {
        final medicine = Map<String, dynamic>.from(data['medicine'] as Map);
        final generic = medicine['generic'] is Map ? Map<String, dynamic>.from(medicine['generic'] as Map) : null;
        final others = (medicine['other_strengths'] as List? ?? const []).whereType<Map>();
        final alternatives = (medicine['alternatives'] as List? ?? const []).whereType<Map>();
        final genericId = _int(medicine['generic_id']);
        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(_text(medicine['name']), style: const TextStyle(fontSize: 26, fontWeight: FontWeight.bold)),
            const SizedBox(height: 4),
            Text('${_text(medicine['dosage_form'])}  •  ${_text(medicine['strength'])}',
                style: const TextStyle(fontSize: 16)),
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    _fact('Generic', _text(medicine['generic_name']),
                        onTap: genericId == null
                            ? null
                            : () => context.go(medicineGenericRoute(genericId, doctor: doctor))),
                    _fact('Drug class', _text(medicine['drug_class'])),
                    _fact('Manufacturer', _text(medicine['manufacturer'])),
                    _fact('Price', _text(medicine['price'])),
                    _fact('Pack', _text(medicine['pack'])),
                    _fact('Type', _text(medicine['type'])),
                  ],
                ),
              ),
            ),
            if (generic != null) ...[
              _heading('About ${_text(generic['name'])}'),
              ..._monograph(Map<String, dynamic>.from(generic['sections'] as Map? ?? const {})),
            ],
            if (others.isNotEmpty) ...[
              _heading('Other forms of ${_text(medicine['name'])}'),
              ...others.map((p) => MedicineProductTile(product: Map<String, dynamic>.from(p), doctor: doctor, dense: true)),
            ],
            if (alternatives.isNotEmpty) ...[
              _heading('Same medicine from other companies '
                  '(${medicine['alternatives_total']}, cheapest first)'),
              ...alternatives.map((p) => MedicineProductTile(product: Map<String, dynamic>.from(p), doctor: doctor, dense: true)),
            ],
            _note(),
          ],
        );
      },
    );
  }
}

/// A generic: its prescribing information and every product that contains it.
class GenericDetailPage extends StatelessWidget {
  const GenericDetailPage({super.key, required this.genericId, this.doctor = false});

  final int genericId;
  final bool doctor;

  @override
  Widget build(BuildContext context) {
    return _Loader(
      key: ValueKey('generic-$genericId'),
      load: () => ApiService.getGeneric(genericId, doctor: doctor),
      builder: (data) {
        final generic = Map<String, dynamic>.from(data['generic'] as Map);
        final products = (generic['products'] as List? ?? const []).whereType<Map>();
        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Text(_text(generic['name']), style: const TextStyle(fontSize: 26, fontWeight: FontWeight.bold)),
            const SizedBox(height: 4),
            Text([_text(generic['drug_class']), '${generic['brand_count']} products']
                .where((s) => s.isNotEmpty)
                .join('  •  ')),
            const SizedBox(height: 12),
            ..._monograph(Map<String, dynamic>.from(generic['sections'] as Map? ?? const {})),
            _heading('Products (${generic['products_total']})'),
            ...products.map((p) => MedicineProductTile(product: Map<String, dynamic>.from(p), doctor: doctor, dense: true)),
            _note(),
          ],
        );
      },
    );
  }
}

Widget _fact(String label, String value, {VoidCallback? onTap}) {
  if (value.isEmpty) return const SizedBox.shrink();
  return Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(width: 120, child: Text(label, style: TextStyle(color: Colors.grey.shade700))),
        Expanded(
          child: onTap == null
              ? SelectableText(value)
              : InkWell(
                  onTap: onTap,
                  child: Text(value,
                      style: const TextStyle(color: Colors.teal, decoration: TextDecoration.underline)),
                ),
        ),
      ],
    ),
  );
}
