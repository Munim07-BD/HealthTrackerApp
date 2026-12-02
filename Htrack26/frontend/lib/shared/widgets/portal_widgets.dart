import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/utils/formatters.dart';

/// Loads [future] and shows a spinner, an error with Retry, or [builder].
class AsyncBody<T> extends StatelessWidget {
  final Future<T> future;
  final Widget Function(BuildContext context, T data) builder;
  final VoidCallback onRetry;

  const AsyncBody({
    super.key,
    required this.future,
    required this.builder,
    required this.onRetry,
  });

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<T>(
      future: future,
      builder: (context, snapshot) {
        if (snapshot.connectionState != ConnectionState.done) {
          return const Center(child: CircularProgressIndicator());
        }
        if (snapshot.hasError) {
          return Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.error_outline, color: Colors.red.shade400, size: 40),
                  const SizedBox(height: 12),
                  Text(
                    Fmt.errorText(snapshot.error!),
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 12),
                  OutlinedButton(onPressed: onRetry, child: const Text('Retry')),
                ],
              ),
            ),
          );
        }
        return builder(context, snapshot.data as T);
      },
    );
  }
}

class InitialsAvatar extends StatelessWidget {
  final Object? name;
  final double radius;

  const InitialsAvatar(this.name, {super.key, this.radius = 20});

  @override
  Widget build(BuildContext context) {
    return CircleAvatar(
      radius: radius,
      backgroundColor: Colors.teal.withValues(alpha: 0.12),
      foregroundColor: Colors.teal.shade800,
      child: Text(
        Fmt.initials(name),
        style: TextStyle(fontWeight: FontWeight.w700, fontSize: radius * 0.7),
      ),
    );
  }
}

class StatusChip extends StatelessWidget {
  final String label;
  final Color color;

  const StatusChip(this.label, {super.key, required this.color});

  /// Colour for trend labels and access flags coming from the API.
  static Color colorFor(String label) {
    switch (label.toLowerCase()) {
      case 'trend':
      case 'rising':
      case 'falling':
      case 'sudden change':
      case 'out of range':
        return Colors.orange.shade800;
      case 'ending':
      case 'pending':
        return Colors.amber.shade800;
      case 'active':
      case 'approved':
      case 'stable':
      case 'open now':
      case 'custom hours':
        return Colors.teal.shade700;
      case 'revoked':
      case 'declined':
      case 'rejected':
      case 'suspended':
      case 'inactive':
      case 'access off':
        return Colors.red.shade700;
      case 'default hours':
        return Colors.indigo.shade600;
      default:
        return Colors.grey.shade700;
    }
  }

  factory StatusChip.auto(String label, {Key? key}) =>
      StatusChip(label, key: key, color: colorFor(label));

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Text(
        label[0].toUpperCase() + label.substring(1),
        style: TextStyle(color: color, fontWeight: FontWeight.w600, fontSize: 12),
      ),
    );
  }
}

class SectionLabel extends StatelessWidget {
  final String text;

  const SectionLabel(this.text, {super.key});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 20, 4, 8),
      child: Text(
        text.toUpperCase(),
        style: TextStyle(
          fontSize: 12,
          letterSpacing: 1.2,
          fontWeight: FontWeight.w700,
          color: Colors.grey.shade600,
        ),
      ),
    );
  }
}

/// A muted explanatory line, as used under headings throughout the designs.
class HintText extends StatelessWidget {
  final String text;
  final IconData? icon;

  const HintText(this.text, {super.key, this.icon});

  @override
  Widget build(BuildContext context) {
    final style = TextStyle(color: Colors.grey.shade700, fontSize: 13);
    if (icon == null) return Text(text, style: style);
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 16, color: Colors.grey.shade600),
        const SizedBox(width: 8),
        Expanded(child: Text(text, style: style)),
      ],
    );
  }
}

void showSnack(BuildContext context, String message, {bool isError = false}) {
  ScaffoldMessenger.of(context).showSnackBar(
    SnackBar(
      content: Text(message),
      backgroundColor: isError ? Colors.red.shade700 : Colors.teal,
    ),
  );
}

typedef DoctorSearch = Future<List<Map<String, dynamic>>> Function(
  String query,
  String? specialty,
);

/// Lets the user search verified doctors and pick one. Returns the doctor map.
Future<Map<String, dynamic>?> pickDoctor(
  BuildContext context, {
  required DoctorSearch search,
  required String title,
  String? message,
  List<String> specialties = const [],
  String? initialSpecialty,
}) {
  return showDialog<Map<String, dynamic>>(
    context: context,
    builder: (_) => _DoctorPickerDialog(
      search: search,
      title: title,
      message: message,
      specialties: specialties,
      initialSpecialty: initialSpecialty,
    ),
  );
}

class _DoctorPickerDialog extends StatefulWidget {
  final DoctorSearch search;
  final String title;
  final String? message;
  final List<String> specialties;
  final String? initialSpecialty;

  const _DoctorPickerDialog({
    required this.search,
    required this.title,
    required this.message,
    required this.specialties,
    required this.initialSpecialty,
  });

  @override
  State<_DoctorPickerDialog> createState() => _DoctorPickerDialogState();
}

class _DoctorPickerDialogState extends State<_DoctorPickerDialog> {
  final _query = TextEditingController();
  Timer? _debounce;
  String? _specialty;
  late Future<List<Map<String, dynamic>>> _results;

  @override
  void initState() {
    super.initState();
    _specialty = widget.initialSpecialty;
    _results = widget.search('', _specialty);
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _query.dispose();
    super.dispose();
  }

  void _reload() {
    setState(() {
      _results = widget.search(_query.text.trim(), _specialty);
    });
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.title),
      content: SizedBox(
        width: 420,
        height: 440,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (widget.message != null) ...[
              HintText(widget.message!),
              const SizedBox(height: 12),
            ],
            TextField(
              controller: _query,
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search),
                hintText: 'Search by name or specialty',
                border: OutlineInputBorder(),
                isDense: true,
              ),
              onChanged: (_) {
                _debounce?.cancel();
                _debounce = Timer(const Duration(milliseconds: 350), _reload);
              },
            ),
            if (widget.specialties.isNotEmpty) ...[
              const SizedBox(height: 10),
              DropdownButtonFormField<String?>(
                initialValue: _specialty,
                isExpanded: true,
                decoration: const InputDecoration(
                  labelText: 'Specialty',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
                items: [
                  const DropdownMenuItem<String?>(
                    value: null,
                    child: Text('Any specialty'),
                  ),
                  for (final s in widget.specialties)
                    DropdownMenuItem<String?>(value: s, child: Text(s)),
                ],
                onChanged: (value) {
                  _specialty = value;
                  _reload();
                },
              ),
            ],
            const SizedBox(height: 8),
            Expanded(
              child: FutureBuilder<List<Map<String, dynamic>>>(
                future: _results,
                builder: (context, snapshot) {
                  if (snapshot.connectionState != ConnectionState.done) {
                    return const Center(child: CircularProgressIndicator());
                  }
                  if (snapshot.hasError) {
                    return Center(child: Text(Fmt.errorText(snapshot.error!)));
                  }
                  final doctors = snapshot.data ?? [];
                  if (doctors.isEmpty) {
                    return const Center(
                      child: Text(
                        'No verified doctors found.',
                        textAlign: TextAlign.center,
                      ),
                    );
                  }
                  return ListView.separated(
                    itemCount: doctors.length,
                    separatorBuilder: (_, _) => const Divider(height: 1),
                    itemBuilder: (context, i) {
                      final d = doctors[i];
                      return ListTile(
                        leading: InitialsAvatar(d['full_name']),
                        title: Text(Fmt.doctorName(d)),
                        subtitle: Text('${d['specialty']} · Verified'),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => Navigator.pop(context, d),
                      );
                    },
                  );
                },
              ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
      ],
    );
  }
}

List<Map<String, dynamic>> mapList(Object? value) => value is List
    ? value.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList()
    : <Map<String, dynamic>>[];
