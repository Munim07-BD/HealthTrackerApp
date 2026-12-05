import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// Referrals this doctor has sent, and whether each patient approved them.
class DoctorReferralsPage extends StatefulWidget {
  const DoctorReferralsPage({super.key});

  @override
  State<DoctorReferralsPage> createState() => _DoctorReferralsPageState();
}

class _DoctorReferralsPageState extends State<DoctorReferralsPage> {
  late Future<List<Map<String, dynamic>>> _referrals;

  static const _labels = {
    'pending': 'Waiting for patient',
    'active': 'Approved',
    'declined': 'Declined',
    'revoked': 'Ended by patient',
    'expired': 'Expired',
    'ended': 'Ended',
  };

  @override
  void initState() {
    super.initState();
    _referrals = _load();
  }

  Future<List<Map<String, dynamic>>> _load() async =>
      mapList((await ApiService.doctorRequest('referrals'))['referrals']);

  void _reload() => setState(() => _referrals = _load());

  @override
  Widget build(BuildContext context) {
    return AsyncBody<List<Map<String, dynamic>>>(
      future: _referrals,
      onRetry: _reload,
      builder: (context, referrals) => RefreshIndicator(
        onRefresh: () async => _reload(),
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            const HintText(
              'Patients must approve each referral before the new doctor can see anything. '
              'Refer a patient from their overview page.',
            ),
            const SectionLabel('Referrals sent'),
            if (referrals.isEmpty)
              const Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: Text('You have not referred any patients yet.')),
              ),
            for (final r in referrals) _tile(r),
          ],
        ),
      ),
    );
  }

  Widget _tile(Map<String, dynamic> r) {
    final patient = r['patient'] is Map ? r['patient'] as Map : const {};
    final status = '${r['status']}';
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    '${patient['full_name'] ?? 'Patient'} to ${Fmt.doctorName(r['doctor'])}',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                ),
                StatusChip(
                  _labels[status] ?? status,
                  color: StatusChip.colorFor(status),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text(
              '${(r['doctor'] as Map?)?['specialty'] ?? ''} · sent ${Fmt.date(r['created_at'])}',
              style: TextStyle(color: Colors.grey.shade700, fontSize: 13),
            ),
            if ((r['reason'] ?? '').toString().isNotEmpty) ...[
              const SizedBox(height: 6),
              Text('"${r['reason']}"', style: const TextStyle(fontStyle: FontStyle.italic)),
            ],
          ],
        ),
      ),
    );
  }
}
