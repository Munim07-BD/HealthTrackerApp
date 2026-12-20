import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';

class PrescriptionsPage extends StatefulWidget {
  const PrescriptionsPage({super.key});

  @override
  State<PrescriptionsPage> createState() => _PrescriptionsPageState();
}

class _PrescriptionsPageState extends State<PrescriptionsPage> {
  List<dynamic> _prescriptions = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadPrescriptions();
  }

  Future<void> _loadPrescriptions() async {
    if (!mounted) return;

    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      final patient = await ApiService.getSavedPatient();

      if (patient == null) {
        throw Exception('Please log in to view your prescriptions.');
      }

      final patientId = int.tryParse(patient['id']?.toString() ?? '');

      if (patientId == null || patientId <= 0) {
        throw Exception('Invalid patient session. Please log in again.');
      }

      final response = await ApiService.getPatientPrescriptions(patientId);

      final data = response['prescriptions'];

      if (data is! List) {
        throw Exception('Invalid prescriptions response from server.');
      }

      if (!mounted) return;

      setState(() {
        _prescriptions = List<dynamic>.from(data);
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;

      setState(() {
        _error = e.toString().replaceFirst('Exception: ', '');
        _loading = false;
      });
    }
  }

  String _field(Map<String, dynamic> prescription, String key) {
    final value = prescription[key]?.toString().trim() ?? '';
    return value.isEmpty ? 'Not provided' : value;
  }

  Widget _buildPrescriptionCard(dynamic item) {
    if (item is! Map) {
      return const SizedBox.shrink();
    }

    final prescription = Map<String, dynamic>.from(item);

    final doctor = _field(prescription, 'doctor_name');
    final date = _field(prescription, 'prescribed_date');
    final details = _field(prescription, 'prescription_details');
    final consultationId = _field(prescription, 'consultation_id');
    final prescriptionId = _field(prescription, 'id');

    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: ExpansionTile(
        leading: const Icon(Icons.receipt_long_outlined, color: Colors.teal),
        title: Text(
          doctor,
          style: const TextStyle(fontWeight: FontWeight.bold),
        ),
        subtitle: Text('Prescribed date: $date'),
        childrenPadding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        expandedCrossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Prescription ID: $prescriptionId'),
          const SizedBox(height: 6),
          Text('Consultation ID: $consultationId'),
          const SizedBox(height: 16),
          const Text(
            'Prescription details',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          SelectableText(details),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }

    if (_error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.error_outline, color: Colors.red, size: 48),
              const SizedBox(height: 12),
              Text(_error!, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              ElevatedButton.icon(
                onPressed: _loadPrescriptions,
                icon: const Icon(Icons.refresh),
                label: const Text('Retry'),
              ),
            ],
          ),
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: _loadPrescriptions,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(20),
        children: [
          Row(
            children: [
              const Expanded(
                child: Text(
                  'My Prescriptions',
                  style: TextStyle(fontSize: 23, fontWeight: FontWeight.bold),
                ),
              ),
              IconButton(
                onPressed: _loadPrescriptions,
                icon: const Icon(Icons.refresh),
                tooltip: 'Refresh prescriptions',
              ),
            ],
          ),
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerLeft,
            child: OutlinedButton.icon(
              onPressed: () => context.go('/prescriptions/read'),
              icon: const Icon(Icons.document_scanner_outlined),
              label: const Text('Read a prescription photo'),
            ),
          ),
          const SizedBox(height: 8),
          Text(
            'Total prescriptions: ${_prescriptions.length}',
            style: TextStyle(color: Colors.grey.shade700),
          ),
          const SizedBox(height: 20),
          if (_prescriptions.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 50),
              child: Column(
                children: [
                  Icon(
                    Icons.receipt_long_outlined,
                    size: 55,
                    color: Colors.grey,
                  ),
                  SizedBox(height: 12),
                  Text('No prescriptions found.', textAlign: TextAlign.center),
                  SizedBox(height: 6),
                  Text(
                    'Your prescriptions will appear here when available.',
                    textAlign: TextAlign.center,
                  ),
                ],
              ),
            )
          else
            ..._prescriptions.map(_buildPrescriptionCard),
        ],
      ),
    );
  }
}
