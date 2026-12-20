import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/features/medicines/presentation/pages/medicine_pages.dart';

/// Reads medicine names from a photo of a handwritten prescription using the
/// offline handwriting model trained on Bangladeshi prescription datasets.
class PrescriptionReaderPage extends StatefulWidget {
  const PrescriptionReaderPage({super.key, this.doctor = false});

  /// Uses the doctor endpoint (verified doctors) instead of the patient one.
  final bool doctor;

  @override
  State<PrescriptionReaderPage> createState() => _PrescriptionReaderPageState();
}

class _PrescriptionReaderPageState extends State<PrescriptionReaderPage> {
  static const int _maxFileSize = 10 * 1024 * 1024;

  Uint8List? _image;
  String? _fileName;
  bool _reading = false;
  String? _error;
  Map<String, dynamic>? _result;

  Future<void> _pickAndRead() async {
    if (_reading) return;
    try {
      final files = await FilePicker.pickFiles(
        dialogTitle: 'Select a prescription photo',
        type: FileType.custom,
        allowedExtensions: ['jpg', 'jpeg', 'png', 'webp'],
      );
      if (!mounted || files.isEmpty) return;
      final file = files.first;
      final bytes = await file.readAsBytes();
      if (bytes.isEmpty || bytes.length > _maxFileSize) {
        setState(() => _error = 'Choose an image under 10 MB.');
        return;
      }
      setState(() {
        _image = bytes;
        _fileName = file.name;
        _reading = true;
        _error = null;
        _result = null;
      });
      final response = await ApiService.readHandwrittenPrescription(
        fileName: file.name,
        bytes: bytes,
        doctor: widget.doctor,
      );
      if (!mounted) return;
      setState(() {
        _result = response;
        _reading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
        _reading = false;
      });
    }
  }

  List<Map<String, dynamic>> _list(String key) =>
      (_result?[key] as List? ?? const []).whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList();

  Widget _medicineTile(Map<String, dynamic> medicine) {
    String text(dynamic v) => v?.toString().trim() ?? '';
    final similarity = (medicine['similarity'] as num?)?.toDouble() ?? 0;
    final exact = similarity >= 0.999;
    final product = medicine['product'] is Map ? Map<String, dynamic>.from(medicine['product'] as Map) : null;
    final instructions = medicine['instructions'] is Map
        ? Map<String, dynamic>.from(medicine['instructions'] as Map)
        : <String, dynamic>{};
    final generic = text(medicine['generic_name']);
    final readAs = text(medicine['read_as']);
    final brandId = int.tryParse(text(product?['brand_id']));
    final genericId = int.tryParse(text(medicine['generic_id']));
    final variants = (medicine['variants_total'] as num?)?.toInt() ?? 0;

    final facts = <String>[
      if (product != null) '${text(product['dosage_form'])} • ${text(product['strength'])}',
      if (generic.isNotEmpty) 'Generic: $generic',
      if (text(medicine['drug_class']).isNotEmpty) text(medicine['drug_class']),
      if (product != null && text(product['manufacturer']).isNotEmpty) text(product['manufacturer']),
      if (product != null && text(product['price']).isNotEmpty) text(product['price']),
      if (product == null && variants > 1) '$variants forms/strengths - open to see them all',
    ];
    final howToTake = <String>[
      if (text(instructions['dose']).isNotEmpty)
        '${instructions['dose']} (${text(instructions['dose_meaning'])})',
      if (text(instructions['frequency']).isNotEmpty) text(instructions['frequency']),
      if (text(instructions['timing']).isNotEmpty) text(instructions['timing']),
      if (text(instructions['duration']).isNotEmpty) 'for ${instructions['duration']}',
    ];
    final route = brandId != null
        ? medicineProductRoute(brandId, doctor: widget.doctor)
        : (medicine['kind'] == 'generic' && genericId != null)
            ? medicineGenericRoute(genericId, doctor: widget.doctor)
            : (variants > 0 ? '${medicinesRoute(doctor: widget.doctor)}?q=${Uri.encodeComponent(text(medicine['name']))}' : null);

    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: InkWell(
        onTap: route == null ? null : () => context.go(route),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(exact ? Icons.medication : Icons.medication_outlined,
                  color: exact ? Colors.teal : Colors.orange),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(text(medicine['name']),
                        style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
                    const SizedBox(height: 4),
                    ...facts.map((f) => Text(f)),
                    if (howToTake.isNotEmpty) ...[
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 6,
                        runSpacing: 6,
                        children: howToTake
                            .map((h) => Chip(
                                  label: Text(h),
                                  visualDensity: VisualDensity.compact,
                                  backgroundColor: Colors.teal.shade50,
                                ))
                            .toList(),
                      ),
                    ],
                    const SizedBox(height: 6),
                    Text(
                      exact ? 'Read exactly' : 'Read as "$readAs" (closest known name)'
                      ' • match ${(similarity * 100).round()}%',
                      style: TextStyle(color: Colors.grey.shade600, fontSize: 12),
                    ),
                  ],
                ),
              ),
              if (route != null) const Icon(Icons.chevron_right),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final medicines = _list('medicines');
    final lines = _list('lines');
    return ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Text(
          'Read Prescription',
          style: TextStyle(fontSize: 23, fontWeight: FontWeight.bold),
        ),
        const SizedBox(height: 8),
        Text(
          'Upload a clear photo of a prescription or of one '
          'medicine name. Medicines are matched against the Bangladesh medicine '
          'database with their strength, dose and price. Everything is read on this '
          'computer; nothing is uploaded to the internet or saved.',
          style: TextStyle(color: Colors.grey.shade700),
        ),
        const SizedBox(height: 16),
        Align(
          alignment: Alignment.centerLeft,
          child: ElevatedButton.icon(
            onPressed: _reading ? null : _pickAndRead,
            icon: _reading
                ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.document_scanner_outlined),
            label: Text(_reading
                ? 'Reading…'
                : (_image == null ? 'Choose photo' : 'Choose another photo')),
          ),
        ),
        if (_error != null) ...[
          const SizedBox(height: 12),
          Text(_error!, style: const TextStyle(color: Colors.red)),
        ],
        if (_image != null) ...[
          const SizedBox(height: 16),
          ConstrainedBox(
            constraints: const BoxConstraints(maxHeight: 280),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: Image.memory(_image!, fit: BoxFit.contain, semanticLabel: _fileName),
            ),
          ),
        ],
        if (_result != null) ...[
          const SizedBox(height: 20),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: Colors.orange.shade50,
              border: Border.all(color: Colors.orange.shade200),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.info_outline, color: Colors.orange.shade800),
                const SizedBox(width: 10),
                Expanded(child: Text(_result!['disclaimer']?.toString() ?? '')),
              ],
            ),
          ),
          const SizedBox(height: 16),
          Text(
            'Medicines found (${medicines.length})',
            style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          if (medicines.isEmpty)
            const Text('No known medicine names were recognised. Try a sharper photo, '
                'or crop it to the medicine part of the prescription.')
          else
            ...medicines.map(_medicineTile),
          if (lines.isNotEmpty) ...[
            const SizedBox(height: 12),
            ExpansionTile(
              tilePadding: EdgeInsets.zero,
              title: Text('Everything the reader saw (${lines.length} lines)'),
              children: [
                for (final line in lines)
                  ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.text_fields, size: 18, color: Colors.grey),
                    title: SelectableText(line['text']?.toString() ?? ''),
                  ),
              ],
            ),
          ],
        ],
      ],
    );
  }
}
