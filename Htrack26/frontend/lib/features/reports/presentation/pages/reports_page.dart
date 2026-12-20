import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/services/report_file_opener/report_file_opener.dart';
import 'package:htrack26/shared/widgets/lab_widgets.dart';

class ReportsPage extends StatefulWidget {
  const ReportsPage({super.key});

  @override
  State<ReportsPage> createState() => _ReportsPageState();
}

class _SelectedReport {
  final String name;
  final Uint8List bytes;

  const _SelectedReport({required this.name, required this.bytes});
}

class _ReportsPageState extends State<ReportsPage> {
  static const int _maxFileSize = 10 * 1024 * 1024;

  int? _patientId;

  List<Map<String, dynamic>> _savedReports = [];

  /// Report id -> (values saved from it, how many are out of range).
  Map<int, (int, int)> _valueCounts = {};

  final List<_SelectedReport> _selectedFiles = [];

  bool _loading = true;
  bool _uploading = false;
  bool _picking = false;

  int? _openingReportId;

  int? _deletingReportId;

  String? _error;

  @override
  void initState() {
    super.initState();
    _loadPatientAndReports();
  }

  // LOAD PATIENT AND REPORTS

  Future<void> _loadPatientAndReports() async {
    if (!mounted) return;

    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      final patient = await ApiService.getSavedPatient();

      final id = int.tryParse(
        (patient?['id'] ?? patient?['patient_id']).toString(),
      );

      if (id == null) {
        throw Exception('Please log in again to view your reports.');
      }

      final reports = await ApiService.getPatientReports(id);

      final counts = <int, (int, int)>{};
      try {
        final results = await ApiService.patientRequest('results');
        for (final r in results['results'] as List? ?? []) {
          final reportId = (r['report_id'] as num?)?.toInt();
          if (reportId == null) continue;
          final (n, out) = counts[reportId] ?? (0, 0);
          final isOut = LabReading.fromResult(Map<String, dynamic>.from(r as Map)).status.isOut;
          counts[reportId] = (n + 1, out + (isOut ? 1 : 0));
        }
      } catch (_) {
        // The counts are extra information; the list still shows without them.
      }

      if (!mounted) return;

      setState(() {
        _patientId = id;
        _savedReports = reports;
        _valueCounts = counts;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;

      setState(() {
        _loading = false;
        _error = error.toString();
      });
    }
  }

  // SELECT REPORTS

  Future<void> _selectReports() async {
    if (_picking || _uploading) return;

    setState(() => _picking = true);

    try {
      final files = await FilePicker.pickFiles(
        dialogTitle: 'Select Medical Reports',
        type: FileType.custom,
        allowedExtensions: ['pdf', 'jpg', 'jpeg', 'png'],
      );

      if (!mounted || files.isEmpty) return;

      for (final file in files) {
        final fileSize = file.lengthSync();

        if (fileSize != null && fileSize > _maxFileSize) {
          _showMessage('${file.name} exceeds the 10 MB limit.');
          continue;
        }

        if (_selectedFiles.any((item) => item.name == file.name)) {
          _showMessage('${file.name} is already selected.');
          continue;
        }

        final bytes = await file.readAsBytes();

        if (!mounted) return;

        if (bytes.isEmpty) {
          _showMessage('Could not read ${file.name}.');
          continue;
        }

        if (bytes.length > _maxFileSize) {
          _showMessage('${file.name} exceeds the 10 MB limit.');
          continue;
        }

        setState(() {
          _selectedFiles.add(_SelectedReport(name: file.name, bytes: bytes));
        });
      }
    } catch (error) {
      _showMessage('File selection failed: $error');
    } finally {
      if (mounted) {
        setState(() => _picking = false);
      }
    }
  }

  // UPLOAD REPORTS

  Future<void> _uploadReports() async {
    final patientId = _patientId;

    if (patientId == null || _selectedFiles.isEmpty || _uploading || _picking) {
      return;
    }

    setState(() => _uploading = true);

    final failed = <_SelectedReport>[];
    final uploadedIds = <int>[];

    final selectedReports = List<_SelectedReport>.from(_selectedFiles);

    for (final file in selectedReports) {
      try {
        final response = await ApiService.uploadPatientReport(
          patientId: patientId,
          fileName: file.name,
          bytes: file.bytes,
        );
        final reportId = response['report']?['id'];
        if (reportId is int) uploadedIds.add(reportId);
      } catch (error) {
        failed.add(file);

        _showMessage('Upload failed for ${file.name}: $error');
      }
    }

    if (!mounted) return;

    setState(() {
      _selectedFiles
        ..clear()
        ..addAll(failed);

      _uploading = false;
    });

    await _loadPatientAndReports();
    if (!mounted) return;

    if (failed.isEmpty) {
      if (uploadedIds.length == 1) {
        context.go('/reports/${uploadedIds.single}/review');
        return;
      }
      _showMessage('Reports uploaded successfully.');
    } else {
      _showMessage('${failed.length} report(s) could not be uploaded.');
    }
  }

  // OPEN SAVED REPORT

  Future<void> _openReport(Map<String, dynamic> report) async {
    final patientId = _patientId;

    final reportId = int.tryParse(report['id'].toString());

    if (patientId == null || reportId == null) {
      _showMessage('Invalid report information.');
      return;
    }

    if (_openingReportId != null) return;

    setState(() {
      _openingReportId = reportId;
    });

    try {
      await openReportFile(
        fileName: report['original_filename']?.toString() ?? 'report',
        mimeType: report['file_type']?.toString() ?? 'application/octet-stream',
        loadBytes: () async {
          final bytes = await ApiService.getPatientReportFile(
            patientId: patientId,
            reportId: reportId,
          );

          if (bytes.isEmpty) {
            throw Exception('The report file is empty.');
          }

          return bytes;
        },
      );
    } catch (error) {
      _showMessage('Could not open report: $error');
    } finally {
      if (mounted) {
        setState(() {
          _openingReportId = null;
        });
      }
    }
  }

  // SHOW MESSAGE

  void _showMessage(String message) {
    if (!mounted) return;

    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  // FORMAT FILE SIZE

  String _formatSize(dynamic value) {
    final bytes = int.tryParse(value.toString()) ?? 0;

    if (bytes < 1024) {
      return '$bytes B';
    }

    if (bytes < 1024 * 1024) {
      return '${(bytes / 1024).toStringAsFixed(1)} KB';
    }

    return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MB';
  }

  // FILE ICON

  IconData _fileIcon(String name) {
    final lower = name.toLowerCase();

    if (lower.endsWith('.pdf')) {
      return Icons.picture_as_pdf;
    }

    if (lower.endsWith('.jpg') ||
        lower.endsWith('.jpeg') ||
        lower.endsWith('.png')) {
      return Icons.image;
    }

    return Icons.insert_drive_file;
  }

  // SELECTED REPORTS SECTION

  Widget _buildSelectedFiles() {
    if (_selectedFiles.isEmpty) {
      return const SizedBox.shrink();
    }

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Selected Reports',
              style: Theme.of(context).textTheme.titleMedium,
            ),

            const SizedBox(height: 8),

            ..._selectedFiles.map(
              (file) => ListTile(
                leading: Icon(_fileIcon(file.name)),

                title: Text(file.name),

                subtitle: Text(_formatSize(file.bytes.length)),

                trailing: IconButton(
                  icon: const Icon(Icons.delete_outline),

                  tooltip: 'Remove report',

                  onPressed: _uploading || _picking
                      ? null
                      : () {
                          setState(() {
                            _selectedFiles.remove(file);
                          });
                        },
                ),
              ),
            ),

            const SizedBox(height: 12),

            ElevatedButton.icon(
              onPressed: _uploading || _picking ? null : _uploadReports,

              icon: _uploading
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.cloud_upload),

              label: Text(_uploading ? 'Uploading...' : 'Upload Reports'),
            ),
          ],
        ),
      ),
    );
  }

  // DELETE A SAVED REPORT

  Future<void> _deleteReport(Map<String, dynamic> report, int reportId) async {
    final patientId = _patientId;
    if (patientId == null) return;
    final name = report['original_filename']?.toString() ?? 'the report';
    final (valueCount, _) = _valueCounts[reportId] ?? (0, 0);
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete this report?'),
        content: Text(
          'This permanently deletes $name'
          '${valueCount == 0 ? '' : ' and the $valueCount value(s) saved from it'}. '
          'Values you added by hand are not affected.',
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
    setState(() => _deletingReportId = reportId);
    try {
      await ApiService.deletePatientReport(patientId: patientId, reportId: reportId);
      if (!mounted) return;
      setState(() {
        _savedReports.removeWhere((r) => '${r['id']}' == '$reportId');
        _valueCounts.remove(reportId);
        _deletingReportId = null;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Report deleted.'), backgroundColor: Colors.teal),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _deletingReportId = null);
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('$e'.replaceFirst('Exception: ', '')),
        backgroundColor: Colors.red.shade700,
      ));
    }
  }

  // SAVED REPORTS SECTION

  Widget _buildSavedReports() {
    if (_savedReports.isEmpty) {
      return const Card(
        child: Padding(
          padding: EdgeInsets.all(20),
          child: Text('No medical reports uploaded yet.'),
        ),
      );
    }

    return Column(
      children: _savedReports.map((report) {
        final name =
            report['original_filename']?.toString() ?? 'Medical report';

        final reportId = int.tryParse(report['id'].toString());

        final opening =
            _openingReportId != null && _openingReportId == reportId;

        final (valueCount, outCount) = _valueCounts[reportId] ?? (0, 0);

        return Card(
          child: ListTile(
            leading: Icon(_fileIcon(name), size: 32),

            title: Text(name),

            subtitle: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${_formatSize(report['file_size'])}\n${report['created_at'] ?? ''}'),
                Text(
                  valueCount == 0
                      ? 'No values saved yet'
                      : '$valueCount value(s) · $outCount out of range',
                  style: TextStyle(
                    color: outCount > 0 ? Colors.red.shade700 : Colors.teal.shade700,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                if (reportId != null)
                  Wrap(
                    spacing: 4,
                    children: [
                      TextButton(
                        onPressed: () => context.go('/reports/$reportId'),
                        child: const Text('View details'),
                      ),
                      TextButton(
                        onPressed: () => context.go('/reports/$reportId/review'),
                        child: const Text('Review test values'),
                      ),
                      TextButton.icon(
                        style: TextButton.styleFrom(foregroundColor: Colors.red.shade700),
                        onPressed: _deletingReportId != null
                            ? null
                            : () => _deleteReport(report, reportId),
                        icon: _deletingReportId == reportId
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Icon(Icons.delete_outline, size: 18),
                        label: Text(_deletingReportId == reportId ? 'Deleting...' : 'Delete'),
                      ),
                    ],
                  ),
              ],
            ),

            isThreeLine: true,

            trailing: TextButton.icon(
              onPressed: _openingReportId != null
                  ? null
                  : () => _openReport(report),

              icon: opening
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.open_in_new),

              label: Text(opening ? 'Opening...' : 'Open'),
            ),
          ),
        );
      }).toList(),
    );
  }

  // MAIN PAGE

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
              const Icon(Icons.error_outline, size: 48),

              const SizedBox(height: 12),

              Text(_error!, textAlign: TextAlign.center),

              const SizedBox(height: 12),

              ElevatedButton(
                onPressed: _loadPatientAndReports,
                child: const Text('Retry'),
              ),
            ],
          ),
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: _loadPatientAndReports,

      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),

        padding: const EdgeInsets.all(16),

        children: [
          Text(
            'Medical Reports',
            style: Theme.of(context).textTheme.headlineSmall,
          ),

          const SizedBox(height: 16),

          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),

              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,

                children: [
                  Text(
                    'Upload Medical Reports',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),

                  const SizedBox(height: 8),

                  const Text('PDF, JPG, JPEG or PNG'),

                  const SizedBox(height: 4),

                  const Text('Maximum file size: 10 MB'),

                  const SizedBox(height: 12),

                  ElevatedButton.icon(
                    onPressed: _picking || _uploading ? null : _selectReports,

                    icon: const Icon(Icons.attach_file),

                    label: Text(_picking ? 'Selecting...' : 'Select Reports'),
                  ),
                ],
              ),
            ),
          ),

          const SizedBox(height: 12),

          _buildSelectedFiles(),

          const SizedBox(height: 20),

          Row(
            children: [
              Expanded(
                child: Text(
                  'Saved Reports',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),

              IconButton(
                onPressed: _uploading || _picking
                    ? null
                    : _loadPatientAndReports,

                icon: const Icon(Icons.refresh),

                tooltip: 'Refresh reports',
              ),
            ],
          ),

          const SizedBox(height: 8),

          Text('Total reports displayed: ${_savedReports.length}'),

          const SizedBox(height: 8),

          _buildSavedReports(),
        ],
      ),
    );
  }
}
