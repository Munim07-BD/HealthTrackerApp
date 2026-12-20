import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/shared/widgets/access_hours_widgets.dart';
import 'package:htrack26/shared/widgets/account_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

class DoctorProfilePage extends StatefulWidget {
  const DoctorProfilePage({super.key});

  @override
  State<DoctorProfilePage> createState() => _DoctorProfilePageState();
}

class _DoctorProfilePageState extends State<DoctorProfilePage> {
  late Future<Map<String, dynamic>> _doctor = ApiService.refreshDoctor();
  late Future<Map<String, dynamic>> _access = ApiService.doctorRequest('prescription-access');

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _doctor,
      onRetry: () => setState(() => _doctor = ApiService.refreshDoctor()),
      builder: (context, d) => ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Row(
            children: [
              InitialsAvatar(d['full_name'], radius: 28),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      Fmt.doctorName(d),
                      style: const TextStyle(fontSize: 21, fontWeight: FontWeight.bold),
                    ),
                    Text('Doctor account · ${d['specialty']}'),
                  ],
                ),
              ),
              StatusChip.auto('${d['verification_status']}'),
            ],
          ),
          const SizedBox(height: 16),
          Card(
            color: Colors.white,
            elevation: 0,
            child: Column(
              children: [
                for (final entry in {
                  'Email': d['email'],
                  'Phone': d['phone'],
                  'Specialty': d['specialty'],
                  'Licence number': d['licence_number'],
                }.entries)
                  ListTile(
                    title: Text(entry.key),
                    subtitle: Text('${entry.value ?? 'Not provided'}'),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          const HintText(
            'Patients see only your name, specialty and that you are verified.',
            icon: Icons.lock_outline,
          ),
          const SectionLabel('Prescription and report access'),
          FutureBuilder<Map<String, dynamic>>(
            future: _access,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const LinearProgressIndicator();
              }
              if (snapshot.hasError) {
                return Row(
                  children: [
                    Expanded(child: Text(Fmt.errorText(snapshot.error!))),
                    TextButton(
                      onPressed: () => setState(
                        () => _access = ApiService.doctorRequest('prescription-access'),
                      ),
                      child: const Text('Retry'),
                    ),
                  ],
                );
              }
              final access = Map<String, dynamic>.from(snapshot.data!['prescription_access'] as Map);
              return Column(
                children: [
                  AccessStatusBanner(AccessHours.from(access), title: 'Saved prescriptions'),
                  const SizedBox(height: 8),
                  AccessStatusBanner(AccessHours.from(access['report_access']), title: 'Medical reports'),
                ],
              );
            },
          ),
          const SizedBox(height: 8),
          const HintText(
            "Set by Htrack26 admins. You can open a patient's saved prescriptions and medical reports "
            'only if an admin gave you that access, inside these hours, and only while the patient shares data with you.',
          ),
          const SectionLabel('Sign-in'),
          const Align(
            alignment: Alignment.centerLeft,
            child: ChangePasswordButton(role: ApiService.roleDoctor),
          ),
        ],
      ),
    );
  }
}

/// Screen 4: shown to doctors until an admin approves their licence.
class DoctorPendingPage extends StatefulWidget {
  const DoctorPendingPage({super.key});

  @override
  State<DoctorPendingPage> createState() => _DoctorPendingPageState();
}

class _DoctorPendingPageState extends State<DoctorPendingPage> {
  Map<String, dynamic>? _doctor;
  bool _checking = false;

  @override
  void initState() {
    super.initState();
    ApiService.getSavedDoctor().then((d) {
      if (mounted) setState(() => _doctor = d);
    });
    _check(quiet: true);
  }

  Future<void> _check({bool quiet = false}) async {
    setState(() => _checking = true);
    try {
      final doctor = await ApiService.refreshDoctor();
      if (!mounted) return;
      setState(() => _doctor = doctor);
      if (doctor['verification_status'] == 'approved') {
        showSnack(context, 'Your account is verified. Welcome!');
        context.go('/doctor');
      } else if (!quiet) {
        showSnack(context, 'Still under review.');
      }
    } catch (e) {
      if (!mounted) return;
      if (!quiet) showSnack(context, Fmt.errorText(e), isError: true);
      if ('$e'.contains('log in')) context.go('/login');
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  Future<void> _logout() async {
    try {
      await ApiService.logout();
    } catch (_) {}
    if (mounted) context.go('/login');
  }

  @override
  Widget build(BuildContext context) {
    final rejected = _doctor?['verification_status'] == 'rejected';
    final steps = [
      ('Account created', 'Done'),
      ('Licence submitted', 'Done'),
      ('Admin review', rejected ? 'Not approved' : 'In progress'),
      ('Access to patients', rejected ? 'Unavailable' : 'Waiting'),
    ];

    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Card(
                color: Colors.white,
                elevation: 2,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
                child: Padding(
                  padding: const EdgeInsets.all(28),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text(
                        'DOCTOR ACCOUNT',
                        style: TextStyle(
                          letterSpacing: 1.4,
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: Colors.teal,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        rejected ? 'Your licence was not approved' : 'We are verifying your licence',
                        style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        rejected
                            ? 'An admin could not verify your licence. Contact the Htrack26 team '
                                'if you think this is a mistake.'
                            : 'You will see patient data only after an admin approves your '
                                'account. This usually takes a short while.',
                        style: TextStyle(color: Colors.grey.shade700),
                      ),
                      if (rejected && '${_doctor?['verification_note'] ?? ''}'.isNotEmpty) ...[
                        const SizedBox(height: 12),
                        Container(
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: Colors.red.withValues(alpha: 0.06),
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Text(
                            'Reason from the admin: ${_doctor!['verification_note']}',
                            style: TextStyle(color: Colors.red.shade800),
                          ),
                        ),
                      ],
                      if (_doctor != null) ...[
                        const SizedBox(height: 12),
                        Text(
                          '${Fmt.doctorName(_doctor)} · ${_doctor!['specialty']} · '
                          'licence ${_doctor!['licence_number']}',
                          style: const TextStyle(fontWeight: FontWeight.w600),
                        ),
                      ],
                      const SizedBox(height: 20),
                      for (var i = 0; i < steps.length; i++)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          leading: CircleAvatar(
                            radius: 15,
                            backgroundColor: steps[i].$2 == 'Done'
                                ? Colors.teal
                                : Colors.grey.shade300,
                            foregroundColor:
                                steps[i].$2 == 'Done' ? Colors.white : Colors.black87,
                            child: Text('${i + 1}', style: const TextStyle(fontSize: 13)),
                          ),
                          title: Text(steps[i].$1),
                          trailing: Text(
                            steps[i].$2,
                            style: TextStyle(color: Colors.grey.shade700),
                          ),
                        ),
                      const SizedBox(height: 20),
                      FilledButton.icon(
                        onPressed: _checking ? null : () => _check(),
                        icon: _checking
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Icon(Icons.refresh),
                        label: const Text('Check status again'),
                      ),
                      TextButton(onPressed: _logout, child: const Text('Log out')),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
