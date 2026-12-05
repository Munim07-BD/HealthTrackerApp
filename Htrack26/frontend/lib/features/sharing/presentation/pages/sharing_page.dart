import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

Future<List<Map<String, dynamic>>> _searchDoctors(String query, String? specialty) async {
  final response = await ApiService.patientRequest(
    'doctors',
    query: {'q': query, 'specialty': specialty ?? ''},
  );
  return mapList(response['doctors']);
}

/// Patient side of doctor access: share (16), manage (17), approve referrals (18),
/// and see who viewed the data (20).
class SharingPage extends StatelessWidget {
  final String? specialty;

  const SharingPage({super.key, this.specialty});

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Column(
        children: [
          const Material(
            color: Colors.white,
            child: TabBar(
              labelColor: Colors.teal,
              indicatorColor: Colors.teal,
              tabs: [
                Tab(text: 'Doctor access'),
                Tab(text: 'Who viewed my data'),
              ],
            ),
          ),
          Expanded(
            child: TabBarView(children: [_AccessTab(specialty: specialty), const _AccessLogTab()]),
          ),
        ],
      ),
    );
  }
}

class _AccessTab extends StatefulWidget {
  final String? specialty;

  const _AccessTab({this.specialty});

  @override
  State<_AccessTab> createState() => _AccessTabState();
}

class _AccessTabState extends State<_AccessTab> {
  late Future<Map<String, dynamic>> _sharing;

  @override
  void initState() {
    super.initState();
    _sharing = _load();
  }

  Future<Map<String, dynamic>> _load() => ApiService.patientRequest('sharing');

  void _reload() {
    setState(() {
      _sharing = _load();
    });
  }

  Future<void> _act(String path, String done) async {
    try {
      await ApiService.patientRequest(path, method: 'POST');
      if (!mounted) return;
      showSnack(context, done);
      _reload();
    } catch (e) {
      if (mounted) showSnack(context, Fmt.errorText(e), isError: true);
    }
  }

  Future<void> _revoke(Map<String, dynamic> grant) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text('End access for ${Fmt.doctorName(grant['doctor'])}?'),
        content: const Text(
          'They will stop seeing your data right away. Any colleague or referral '
          'that came through them ends too.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Colors.red.shade700),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Revoke'),
          ),
        ],
      ),
    );
    if (ok == true) await _act('sharing/${grant['id']}/revoke', 'Access ended.');
  }

  Future<void> _findDoctor(List<String> tests) async {
    List<String> specialties = [];
    try {
      specialties = await ApiService.getSpecialties();
    } catch (_) {}
    if (!mounted) return;

    final doctor = await pickDoctor(
      context,
      search: _searchDoctors,
      title: 'Find a doctor',
      message: 'Browse verified doctors. Select a doctor to share test results.',
      specialties: {...specialties, ?widget.specialty}.toList(),
      initialSpecialty: widget.specialty,
    );
    if (doctor == null || !mounted) return;

    if (tests.isEmpty) {
      showSnack(
        context,
        'Add test results on the Health Trends page before sharing them.',
        isError: true,
      );
      return;
    }

    final granted = await showDialog<bool>(
      context: context,
      builder: (_) => _GrantDialog(doctor: doctor, tests: tests),
    );
    if (granted == true && mounted) {
      showSnack(context, 'Access granted to ${Fmt.doctorName(doctor)}.');
      _reload();
    }
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _sharing,
      onRetry: _reload,
      builder: (context, data) {
        final tests = ((data['available_tests'] as List?) ?? []).map((t) => '$t').toList();
        final pending = mapList(data['needs_approval']);
        final active = mapList(data['active']);
        final ended = mapList(data['ended']);

        return RefreshIndicator(
          onRefresh: () async => _reload(),
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              const HintText('Who can see your data right now, and until when.'),
              const SizedBox(height: 6),
              const HintText(
                'Doctors you share with can also read your saved prescriptions, but only during '
                'the hours set by Htrack26 admins. Each time they do, it appears in your access log.',
                icon: Icons.receipt_long_outlined,
              ),
              const SizedBox(height: 14),
              FilledButton.icon(
                onPressed: () => _findDoctor(tests),
                icon: const Icon(Icons.search),
                label: const Text('Find a doctor'),
              ),
              if (pending.isNotEmpty) ...[
                const SectionLabel('Needs your approval'),
                for (final g in pending) _referralCard(g),
              ],
              const SectionLabel('Active'),
              if (active.isEmpty)
                const HintText('No doctor can see your data at the moment.'),
              for (final g in active) _activeCard(g),
              if (ended.isNotEmpty) ...[
                const SectionLabel('Ended'),
                for (final g in ended)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: InitialsAvatar(g['doctor']?['full_name']),
                    title: Text(Fmt.doctorName(g['doctor'])),
                    subtitle: Text(
                      '${(g['test_names'] as List).join(', ')} · ${Fmt.date(g['expires_at'])}',
                    ),
                    trailing: StatusChip.auto('${g['status']}'),
                  ),
              ],
            ],
          ),
        );
      },
    );
  }

  Widget _activeCard(Map<String, dynamic> g) {
    final addedBy = g['added_by'];
    final via = g['kind'] == 'colleague'
        ? 'Added by ${Fmt.doctorName(addedBy)}'
        : g['kind'] == 'referral'
            ? 'Referred by ${Fmt.doctorName(addedBy)}'
            : null;
    return Card(
      color: Colors.white,
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 10, 8, 10),
        child: Row(
          children: [
            InitialsAvatar(g['doctor']?['full_name']),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    Fmt.doctorName(g['doctor']),
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  Text((g['test_names'] as List).join(', ')),
                  Text(
                    'Until ${Fmt.date(g['expires_at'])} · ${Fmt.endsIn(g['expires_at'])}',
                    style: TextStyle(color: Colors.grey.shade700, fontSize: 13),
                  ),
                  if (via != null)
                    Text(via, style: TextStyle(color: Colors.teal.shade700, fontSize: 13)),
                ],
              ),
            ),
            TextButton(
              onPressed: () => _revoke(g),
              style: TextButton.styleFrom(foregroundColor: Colors.red.shade700),
              child: const Text('Revoke'),
            ),
          ],
        ),
      ),
    );
  }

  // Screen 18
  Widget _referralCard(Map<String, dynamic> g) {
    final from = g['added_by'] as Map?;
    final to = g['doctor'] as Map?;
    return Card(
      color: Colors.amber.withValues(alpha: 0.08),
      elevation: 0,
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '${Fmt.doctorName(from)} suggests another doctor',
              style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 16),
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(child: _person('From', from)),
                const Icon(Icons.arrow_forward, color: Colors.grey),
                const SizedBox(width: 8),
                Expanded(child: _person('To', to)),
              ],
            ),
            if ((g['reason'] ?? '').toString().isNotEmpty) ...[
              const SizedBox(height: 10),
              Text('Reason: ${g['reason']}'),
            ],
            const SizedBox(height: 10),
            HintText(
              'If you approve, ${Fmt.doctorName(to)} can see '
              '${(g['test_names'] as List).join(', ')} only, until '
              '${Fmt.date(g['expires_at'])} (the same day as your current grant). '
              'Nothing is shared until you approve.',
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                FilledButton(
                  onPressed: () => _act('sharing/${g['id']}/approve', 'Referral approved.'),
                  child: const Text('Approve referral'),
                ),
                const SizedBox(width: 10),
                OutlinedButton(
                  onPressed: () => _act('sharing/${g['id']}/decline', 'Referral declined.'),
                  child: const Text('Decline'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _person(String label, Map? doctor) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: TextStyle(color: Colors.grey.shade600, fontSize: 12)),
          Text(Fmt.doctorName(doctor), style: const TextStyle(fontWeight: FontWeight.w600)),
          Text('${doctor?['specialty'] ?? ''}', style: const TextStyle(fontSize: 13)),
        ],
      );
}

// Screen 16
class _GrantDialog extends StatefulWidget {
  final Map<String, dynamic> doctor;
  final List<String> tests;

  const _GrantDialog({required this.doctor, required this.tests});

  @override
  State<_GrantDialog> createState() => _GrantDialogState();
}

class _GrantDialogState extends State<_GrantDialog> {
  late final Set<String> _selected = {...widget.tests};
  int _days = 7;
  bool _agreed = false;
  bool _sending = false;
  String? _error;

  Future<void> _grant() async {
    setState(() {
      _sending = true;
      _error = null;
    });
    try {
      await ApiService.patientRequest(
        'sharing',
        method: 'POST',
        body: {
          'doctor_id': widget.doctor['id'],
          'test_names': _selected.toList(),
          'duration_days': _days,
        },
      );
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      setState(() {
        _sending = false;
        _error = Fmt.errorText(e);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final name = Fmt.doctorName(widget.doctor);
    final ends = DateTime.now().add(Duration(days: _days));
    return AlertDialog(
      title: Text('Share with $name'),
      content: SizedBox(
        width: 420,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('${widget.doctor['specialty']} · Verified'),
              const SectionLabel('What to share'),
              for (final t in widget.tests)
                CheckboxListTile(
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  value: _selected.contains(t),
                  title: Text(t),
                  onChanged: _sending
                      ? null
                      : (v) => setState(() => v == true ? _selected.add(t) : _selected.remove(t)),
                ),
              const SectionLabel('For how long'),
              SegmentedButton<int>(
                segments: const [
                  ButtonSegment(value: 1, label: Text('24 hours')),
                  ButtonSegment(value: 7, label: Text('7 days')),
                  ButtonSegment(value: 30, label: Text('30 days')),
                ],
                selected: {_days},
                onSelectionChanged: _sending ? null : (s) => setState(() => _days = s.first),
              ),
              const SizedBox(height: 8),
              HintText(
                'Access ends automatically on ${Fmt.date(ends.toIso8601String())}. '
                'You can end it earlier at any time.',
              ),
              const SizedBox(height: 8),
              CheckboxListTile(
                contentPadding: EdgeInsets.zero,
                value: _agreed,
                controlAffinity: ListTileControlAffinity.leading,
                title: Text(
                  'I agree to share the selected tests with $name for this time. '
                  'Every view is recorded in my access log.',
                  style: const TextStyle(fontSize: 13),
                ),
                onChanged: _sending ? null : (v) => setState(() => _agreed = v == true),
              ),
              if (_error != null)
                Text(_error!, style: TextStyle(color: Colors.red.shade700)),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: _sending ? null : () => Navigator.pop(context, false),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: _sending || !_agreed || _selected.isEmpty ? null : _grant,
          child: const Text('Grant access'),
        ),
      ],
    );
  }
}

class _AccessLogTab extends StatefulWidget {
  const _AccessLogTab();

  @override
  State<_AccessLogTab> createState() => _AccessLogTabState();
}

class _AccessLogTabState extends State<_AccessLogTab> {
  late Future<List<Map<String, dynamic>>> _entries;

  @override
  void initState() {
    super.initState();
    _entries = _load();
  }

  Future<List<Map<String, dynamic>>> _load() async => mapList(
        (await ApiService.patientRequest('access-log', query: {'limit': '100'}))['entries'],
      );

  void _reload() {
    setState(() {
      _entries = _load();
    });
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<List<Map<String, dynamic>>>(
      future: _entries,
      onRetry: _reload,
      builder: (context, entries) => RefreshIndicator(
        onRefresh: () async => _reload(),
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            const HintText(
              'Every access to your data is recorded here. This list cannot be edited.',
            ),
            const SizedBox(height: 10),
            if (entries.isEmpty)
              const Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: Text('Nothing recorded yet.')),
              ),
            for (final e in entries)
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(
                  e['actor'] == 'doctor' ? Icons.medical_services_outlined : Icons.person_outline,
                  color: Colors.teal,
                ),
                title: Text('${e['message']}'),
                subtitle: Text(Fmt.dateTime(e['created_at'])),
              ),
          ],
        ),
      ),
    );
  }
}
