import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';

class ConsultationsPage extends StatefulWidget {
  const ConsultationsPage({super.key});

  @override
  State<ConsultationsPage> createState() => _ConsultationsPageState();
}

class _ConsultationsPageState extends State<ConsultationsPage> {
  bool isLoading = true;
  bool isSubmitting = false;
  String? errorMessage;

  int? patientId;
  List<dynamic> consultations = [];

  final _formKey = GlobalKey<FormState>();
  final _doctorController = TextEditingController();
  final _reasonController = TextEditingController();

  DateTime selectedDate = DateTime.now();

  @override
  void initState() {
    super.initState();
    _loadConsultations();
  }

  @override
  void dispose() {
    _doctorController.dispose();
    _reasonController.dispose();
    super.dispose();
  }

  Future<void> _loadConsultations() async {
    if (!mounted) return;

    setState(() {
      isLoading = true;
      errorMessage = null;
    });

    try {
      final patient = await ApiService.getSavedPatient();

      if (patient == null) {
        throw Exception(
          'Your login session was not found. Please log in again.',
        );
      }

      final rawId = patient['id'] ?? patient['patient_id'];
      final id = rawId is int ? rawId : int.tryParse('$rawId');

      if (id == null || id <= 0) {
        throw Exception('Patient ID is missing from the saved session.');
      }

      final response = await ApiService.getPatientConsultations(id);

      if (!mounted) return;

      setState(() {
        patientId = id;
        consultations = response['consultations'] is List
            ? List<dynamic>.from(response['consultations'])
            : [];
        isLoading = false;
      });
    } catch (error) {
      if (!mounted) return;

      setState(() {
        errorMessage = error.toString().replaceFirst('Exception: ', '');
        isLoading = false;
      });
    }
  }

  Future<void> _chooseDate(
    BuildContext dialogContext,
    StateSetter setDialogState,
  ) async {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);

    final picked = await showDatePicker(
      context: dialogContext,
      initialDate: selectedDate.isBefore(today) ? today : selectedDate,
      firstDate: today,
      lastDate: DateTime(today.year + 3, today.month, today.day),
    );

    if (picked == null || !mounted || !dialogContext.mounted) return;

    setDialogState(() {
      selectedDate = picked;
    });
  }

  String _formatDate(DateTime date) {
    final day = date.day.toString().padLeft(2, '0');
    final month = date.month.toString().padLeft(2, '0');
    return '$day/$month/${date.year}';
  }

  String _dateForApi(DateTime date) {
    final day = date.day.toString().padLeft(2, '0');
    final month = date.month.toString().padLeft(2, '0');
    return '${date.year}-$month-$day';
  }

  Future<void> _createConsultation(
    BuildContext dialogContext,
    StateSetter setDialogState,
  ) async {
    if (!(_formKey.currentState?.validate() ?? false)) return;

    if (patientId == null) {
      _showMessage('Patient information is unavailable.', isError: true);
      return;
    }

    setDialogState(() => isSubmitting = true);

    try {
      await ApiService.createConsultation(
        patientId: patientId!,
        doctorName: _doctorController.text.trim(),
        consultationDate: _dateForApi(selectedDate),
        reason: _reasonController.text.trim(),
      );

      if (!mounted) return;

      if (dialogContext.mounted) {
        Navigator.of(dialogContext).pop();
      }

      _doctorController.clear();
      _reasonController.clear();
      selectedDate = DateTime.now();

      _showMessage('Consultation scheduled successfully.');
      await _loadConsultations();
    } catch (error) {
      if (!mounted) return;

      _showMessage(
        error.toString().replaceFirst('Exception: ', ''),
        isError: true,
      );
    } finally {
      if (mounted) {
        isSubmitting = false;

        if (dialogContext.mounted) {
          setDialogState(() {});
        }
      }
    }
  }

  Future<void> _updateStatus(int consultationId, String status) async {
    try {
      await ApiService.updateConsultationStatus(
        consultationId: consultationId,
        status: status,
      );

      if (!mounted) return;

      _showMessage('Consultation status updated.');
      await _loadConsultations();
    } catch (error) {
      if (!mounted) return;

      _showMessage(
        error.toString().replaceFirst('Exception: ', ''),
        isError: true,
      );
    }
  }

  void _showMessage(String message, {bool isError = false}) {
    if (!mounted) return;

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: isError ? Colors.red.shade700 : Colors.teal,
      ),
    );
  }

  void _showCreateDialog() {
    _doctorController.clear();
    _reasonController.clear();
    selectedDate = DateTime.now();
    isSubmitting = false;

    showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) {
        return StatefulBuilder(
          builder: (dialogContext, setDialogState) {
            return AlertDialog(
              title: const Text('Schedule consultation'),
              content: SizedBox(
                width: 420,
                child: Form(
                  key: _formKey,
                  child: SingleChildScrollView(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        TextFormField(
                          controller: _doctorController,
                          decoration: const InputDecoration(
                            labelText: 'Doctor name',
                            prefixIcon: Icon(Icons.person_outline),
                            border: OutlineInputBorder(),
                          ),
                          validator: (value) {
                            if (value == null || value.trim().length < 2) {
                              return 'Enter the doctor name.';
                            }
                            return null;
                          },
                        ),
                        const SizedBox(height: 16),
                        InkWell(
                          onTap: () =>
                              _chooseDate(dialogContext, setDialogState),
                          child: InputDecorator(
                            decoration: const InputDecoration(
                              labelText: 'Consultation date',
                              prefixIcon: Icon(Icons.calendar_month),
                              border: OutlineInputBorder(),
                            ),
                            child: Text(_formatDate(selectedDate)),
                          ),
                        ),
                        const SizedBox(height: 16),
                        TextFormField(
                          controller: _reasonController,
                          maxLines: 3,
                          decoration: const InputDecoration(
                            labelText: 'Reason for consultation',
                            alignLabelWithHint: true,
                            prefixIcon: Icon(Icons.notes),
                            border: OutlineInputBorder(),
                          ),
                          validator: (value) {
                            if (value == null || value.trim().length < 3) {
                              return 'Please enter a reason.';
                            }
                            return null;
                          },
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              actions: [
                TextButton(
                  onPressed: isSubmitting
                      ? null
                      : () => Navigator.of(dialogContext).pop(),
                  child: const Text('Cancel'),
                ),
                FilledButton.icon(
                  onPressed: isSubmitting
                      ? null
                      : () =>
                            _createConsultation(dialogContext, setDialogState),
                  icon: isSubmitting
                      ? const SizedBox(
                          height: 16,
                          width: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.check),
                  label: const Text('Schedule'),
                ),
              ],
            );
          },
        );
      },
    );
  }

  Color _statusColor(String status) {
    switch (status.toLowerCase()) {
      case 'completed':
        return Colors.green;
      case 'cancelled':
        return Colors.red;
      default:
        return Colors.orange;
    }
  }

  Widget _statusBadge(String status) {
    final color = _statusColor(status);

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        status.toUpperCase(),
        style: TextStyle(
          color: color,
          fontSize: 11,
          fontWeight: FontWeight.bold,
        ),
      ),
    );
  }

  Widget _consultationCard(Map<String, dynamic> item) {
    final idValue = item['id'];
    final id = idValue is int ? idValue : int.tryParse('$idValue');

    final doctor = item['doctor_name']?.toString() ?? 'Doctor';
    final reason = item['reason']?.toString() ?? 'No reason provided';
    final date = item['consultation_date']?.toString() ?? 'Date unavailable';
    final status = item['status']?.toString() ?? 'scheduled';

    return Card(
      elevation: 1,
      color: Colors.white,
      margin: const EdgeInsets.only(bottom: 14),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: Colors.grey.shade200),
      ),
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const CircleAvatar(
                  backgroundColor: Color(0xFFE0F2F1),
                  child: Icon(Icons.medical_services, color: Colors.teal),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    doctor,
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
                _statusBadge(status),
              ],
            ),
            const SizedBox(height: 16),
            Row(
              children: [
                Icon(
                  Icons.calendar_today,
                  size: 16,
                  color: Colors.grey.shade600,
                ),
                const SizedBox(width: 8),
                Expanded(child: Text(date)),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.notes, size: 16, color: Colors.grey.shade600),
                const SizedBox(width: 8),
                Expanded(child: Text(reason)),
              ],
            ),
            if (status.toLowerCase() == 'scheduled' && id != null) ...[
              const SizedBox(height: 12),
              Align(
                alignment: Alignment.centerRight,
                child: TextButton.icon(
                  onPressed: () => _updateStatus(id, 'cancelled'),
                  icon: const Icon(Icons.cancel_outlined, color: Colors.red),
                  label: const Text(
                    'Cancel consultation',
                    style: TextStyle(color: Colors.red),
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF7FAFA),
      appBar: AppBar(
        title: const Text('Consultations'),
        backgroundColor: Colors.white,
        foregroundColor: Colors.teal.shade800,
        elevation: 0,
        actions: [
          IconButton(
            tooltip: 'Refresh',
            onPressed: isLoading ? null : _loadConsultations,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: patientId == null || isLoading ? null : _showCreateDialog,
        backgroundColor: Colors.teal,
        foregroundColor: Colors.white,
        icon: const Icon(Icons.add),
        label: const Text('New consultation'),
      ),
      body: isLoading
          ? const Center(child: CircularProgressIndicator(color: Colors.teal))
          : errorMessage != null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(
                      Icons.error_outline,
                      color: Colors.red,
                      size: 48,
                    ),
                    const SizedBox(height: 12),
                    Text(errorMessage!, textAlign: TextAlign.center),
                    const SizedBox(height: 16),
                    FilledButton.icon(
                      onPressed: _loadConsultations,
                      icon: const Icon(Icons.refresh),
                      label: const Text('Try again'),
                    ),
                  ],
                ),
              ),
            )
          : RefreshIndicator(
              onRefresh: _loadConsultations,
              color: Colors.teal,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 100),
                children: [
                  const Text(
                    'Your consultations',
                    style: TextStyle(
                      fontSize: 24,
                      fontWeight: FontWeight.bold,
                      color: Color(0xFF174B48),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'View and manage your doctor appointments.',
                    style: TextStyle(color: Colors.grey.shade600),
                  ),
                  const SizedBox(height: 22),
                  if (consultations.isEmpty)
                    Card(
                      color: Colors.white,
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 24,
                          vertical: 40,
                        ),
                        child: Column(
                          children: [
                            Icon(
                              Icons.event_available_outlined,
                              size: 56,
                              color: Colors.teal.shade300,
                            ),
                            const SizedBox(height: 16),
                            const Text(
                              'No consultations yet',
                              style: TextStyle(
                                fontSize: 18,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                            const SizedBox(height: 8),
                            Text(
                              'Your scheduled consultations will appear here.',
                              textAlign: TextAlign.center,
                              style: TextStyle(color: Colors.grey.shade600),
                            ),
                          ],
                        ),
                      ),
                    )
                  else ...[
                    Text(
                      '${consultations.length} consultation(s)',
                      style: const TextStyle(
                        fontWeight: FontWeight.w600,
                        color: Colors.teal,
                      ),
                    ),
                    const SizedBox(height: 14),
                    ...consultations.map((item) {
                      if (item is Map) {
                        return _consultationCard(
                          Map<String, dynamic>.from(item),
                        );
                      }
                      return const SizedBox.shrink();
                    }),
                  ],
                ],
              ),
            ),
    );
  }
}
