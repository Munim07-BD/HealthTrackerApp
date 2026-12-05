import 'dart:async';

import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/features/admin/presentation/widgets/admin_widgets.dart';
import 'package:htrack26/shared/widgets/access_hours_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

const _filters = [
  ('pending', 'Pending'),
  ('approved', 'Approved'),
  ('rejected', 'Rejected'),
  ('suspended', 'Suspended'),
  ('all', 'All'),
];

/// Every doctor account, filtered by status, with search.
class AdminDoctorsPage extends StatefulWidget {
  final String initialStatus;

  const AdminDoctorsPage({super.key, this.initialStatus = 'pending'});

  @override
  State<AdminDoctorsPage> createState() => _AdminDoctorsPageState();
}

class _AdminDoctorsPageState extends State<AdminDoctorsPage> {
  final _search = TextEditingController();
  Timer? _debounce;
  late String _status = _filters.any((f) => f.$1 == widget.initialStatus) ? widget.initialStatus : 'pending';
  String _query = '';
  Map<String, dynamic> _counts = {};
  int _reloads = 0;

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<Map<String, dynamic>> _load(int offset) => ApiService.adminRequest(
        'doctors',
        query: {'status': _status, 'q': _query, 'limit': '20', 'offset': '$offset'},
      );

  void _setStatus(String status) => setState(() => _status = status);

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => setState(() => _reloads++),
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          const HintText(
            'Review licences and approve doctors before they can see any patient data. '
            'Suspending a doctor logs them out at once.',
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final (value, label) in _filters)
                ChoiceChip(
                  label: Text(_counts[value] == null ? label : '$label (${_counts[value]})'),
                  selected: _status == value,
                  onSelected: (_) => _setStatus(value),
                ),
            ],
          ),
          const SizedBox(height: 12),
          SearchField(
            controller: _search,
            hint: 'Search by name, email, specialty or licence number',
            onChanged: (_) {
              _debounce?.cancel();
              _debounce = Timer(
                const Duration(milliseconds: 350),
                () => setState(() => _query = _search.text.trim()),
              );
            },
          ),
          const SizedBox(height: 12),
          PagedColumn(
            key: ValueKey('$_status|$_query|$_reloads'),
            load: _load,
            itemsKey: 'doctors',
            totalKey: 'total_doctors',
            onResponse: (response) {
              final counts = response['counts'];
              if (counts is Map) setState(() => _counts = Map<String, dynamic>.from(counts));
            },
            itemBuilder: (context, doctor) => _DoctorCard(doctor),
            empty: EmptyCard(
              icon: Icons.medical_services_outlined,
              title: _query.isEmpty ? 'No doctors here' : 'No matching doctors',
              message: _query.isEmpty
                  ? (_status == 'pending'
                      ? 'No doctor is waiting for approval right now.'
                      : 'Doctors with this status will appear here.')
                  : 'Try another name, email or licence number.',
            ),
          ),
        ],
      ),
    );
  }
}

class _DoctorCard extends StatelessWidget {
  final Map<String, dynamic> doctor;

  const _DoctorCard(this.doctor);

  @override
  Widget build(BuildContext context) {
    final status = '${doctor['account_status']}';
    final hours = AccessHours.from(doctor['prescription_access']);
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 10),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        leading: InitialsAvatar(doctor['full_name']),
        title: Text(Fmt.doctorName(doctor), style: const TextStyle(fontWeight: FontWeight.w600)),
        subtitle: Text(
          '${doctor['specialty']} · licence ${doctor['licence_number']}\n'
          '${doctor['email']}\n'
          '${status == 'approved' ? 'Prescriptions: ${hours.stateLabel.toLowerCase()} · ${hours.summary}' : 'Registered ${Fmt.date(doctor['created_at'])}'}',
        ),
        isThreeLine: true,
        trailing: StatusChip.auto(status),
        onTap: () => context.go('/admin/doctors/${doctor['id']}'),
      ),
    );
  }
}
