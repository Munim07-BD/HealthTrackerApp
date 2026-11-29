import 'dart:async';

import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// Screen 23: patients who have given this doctor active, unexpired access.
class DoctorPatientsPage extends StatefulWidget {
  const DoctorPatientsPage({super.key});

  @override
  State<DoctorPatientsPage> createState() => _DoctorPatientsPageState();
}

class _DoctorPatientsPageState extends State<DoctorPatientsPage> {
  final _search = TextEditingController();
  Timer? _debounce;
  late Future<List<Map<String, dynamic>>> _patients;

  @override
  void initState() {
    super.initState();
    _patients = _load();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<List<Map<String, dynamic>>> _load() async {
    final response = await ApiService.doctorRequest(
      'patients',
      query: {'q': _search.text},
    );
    return mapList(response['patients']);
  }

  void _reload() => setState(() => _patients = _load());

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async {
        _reload();
        await _patients.catchError((_) => <Map<String, dynamic>>[]);
      },
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          const HintText(
            'Only patients with active, unexpired access appear here.',
          ),
          const SizedBox(height: 14),
          TextField(
            controller: _search,
            decoration: InputDecoration(
              prefixIcon: const Icon(Icons.search),
              hintText: 'Search patients by name or Patient ID',
              filled: true,
              fillColor: Colors.white,
              border: OutlineInputBorder(
                borderRadius: BorderRadius.circular(12),
                borderSide: BorderSide.none,
              ),
            ),
            onChanged: (_) {
              _debounce?.cancel();
              _debounce = Timer(const Duration(milliseconds: 350), _reload);
            },
          ),
          const SizedBox(height: 12),
          FutureBuilder<List<Map<String, dynamic>>>(
            future: _patients,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Padding(
                  padding: EdgeInsets.all(40),
                  child: Center(child: CircularProgressIndicator()),
                );
              }
              if (snapshot.hasError) {
                return Padding(
                  padding: const EdgeInsets.all(24),
                  child: Column(
                    children: [
                      Text(Fmt.errorText(snapshot.error!), textAlign: TextAlign.center),
                      TextButton(onPressed: _reload, child: const Text('Retry')),
                    ],
                  ),
                );
              }
              final patients = snapshot.data!;
              if (patients.isEmpty) return _empty();
              return Column(
                children: [for (final card in patients) _PatientCard(card)],
              );
            },
          ),
          const SizedBox(height: 16),
          const HintText(
            "Every time you open a patient, it is recorded in that patient's access log.",
            icon: Icons.visibility_outlined,
          ),
        ],
      ),
    );
  }

  Widget _empty() {
    final searching = _search.text.trim().isNotEmpty;
    return Card(
      color: Colors.white,
      elevation: 0,
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          children: [
            Icon(Icons.people_outline, size: 46, color: Colors.teal.shade300),
            const SizedBox(height: 12),
            Text(
              searching ? 'No matching patients' : 'No patients yet',
              style: const TextStyle(fontSize: 17, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 6),
            Text(
              searching
                  ? 'Try another name or Patient ID.'
                  : 'Patients appear here after they share their results with you '
                      'from the Doctor Access page of their app.',
              textAlign: TextAlign.center,
              style: TextStyle(color: Colors.grey.shade700),
            ),
          ],
        ),
      ),
    );
  }
}

class _PatientCard extends StatelessWidget {
  final Map<String, dynamic> card;

  const _PatientCard(this.card);

  @override
  Widget build(BuildContext context) {
    final patient = Map<String, dynamic>.from(card['patient'] as Map);
    final access = Map<String, dynamic>.from(card['access'] as Map);
    final tests = (access['test_names'] as List?) ?? [];
    final flag = '${card['flag']}';

    return Card(
      color: Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 10),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        leading: InitialsAvatar(patient['full_name']),
        title: Text(
          '${patient['full_name']}',
          style: const TextStyle(fontWeight: FontWeight.w600),
        ),
        subtitle: Text(
          '${patient['patient_code'] ?? ''}\n'
          '${tests.length} ${tests.length == 1 ? 'test' : 'tests'} shared · '
          '${Fmt.endsIn(access['expires_at'])}',
        ),
        isThreeLine: true,
        trailing: StatusChip.auto(flag),
        onTap: () => context.go('/doctor/patients/${patient['id']}'),
      ),
    );
  }
}
