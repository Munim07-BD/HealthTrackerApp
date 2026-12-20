import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';

/// Calls the terms/password endpoints of the logged-in [role].
Future<Map<String, dynamic>> _roleRequest(
  String role,
  String path, {
  String method = 'GET',
  Map<String, dynamic>? body,
}) =>
    switch (role) {
      ApiService.roleDoctor => ApiService.doctorRequest(path, method: method, body: body),
      _ => ApiService.patientRequest(path, method: method, body: body),
    };

String _clean(Object e) => '$e'.replaceFirst('Exception: ', '');

/// Shows [child] once the logged-in account has accepted the current terms;
/// until then shows a short "Before you start" screen. Admins pass through.
class TermsGate extends StatefulWidget {
  final Widget child;

  const TermsGate({super.key, required this.child});

  @override
  State<TermsGate> createState() => _TermsGateState();
}

class _TermsGateState extends State<TermsGate> {
  String? _role;
  bool _loading = true;
  bool _accepted = false;
  bool _ticked = false;
  bool _saving = false;
  String _version = '1';
  String? _error;

  @override
  void initState() {
    super.initState();
    _check();
  }

  Future<void> _check() async {
    final role = await ApiService.getRole();
    if (!mounted) return;
    if (role == null || role == ApiService.roleAdmin || ApiService.acceptedTerms.contains(role)) {
      setState(() {
        _role = role;
        _accepted = true;
        _loading = false;
      });
      return;
    }
    try {
      final status = await _roleRequest(role, 'terms');
      if (status['accepted'] == true) ApiService.acceptedTerms.add(role);
      if (!mounted) return;
      setState(() {
        _role = role;
        _version = '${status['version'] ?? '1'}';
        _accepted = status['accepted'] == true;
        _loading = false;
      });
    } catch (_) {
      // If the check itself fails, the pages still show their own errors.
      if (mounted) {
        setState(() {
          _accepted = true;
          _loading = false;
        });
      }
    }
  }

  Future<void> _accept() async {
    final role = _role;
    if (role == null) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await _roleRequest(role, 'terms', method: 'POST', body: {'version': _version});
      ApiService.acceptedTerms.add(role);
      if (mounted) setState(() => _accepted = true);
    } catch (e) {
      if (mounted) {
        setState(() {
          _saving = false;
          _error = _clean(e);
        });
      }
    }
  }

  Future<void> _signOut() async {
    try {
      await ApiService.logout();
    } catch (_) {
      // The local session is cleared either way.
    }
    if (mounted) context.go('/login');
  }

  List<(IconData, String, String)> get _points => switch (_role) {
        ApiService.roleDoctor => const [
            (Icons.lock_outline, 'Patients decide what you see',
                'You only see the tests a patient has shared with you, and only while access lasts.'),
            (Icons.medical_information_outlined, 'Values come from patients',
                'Values are typed or read from reports by patients. Check the original report before relying on one.'),
            (Icons.history, 'Access is recorded',
                'Each time you open a patient\'s data it is logged and the patient can see it.'),
          ],
        _ => const [
            (Icons.health_and_safety_outlined, 'Not medical advice',
                'Htrack26 keeps and charts your results. Alerts are not a diagnosis. Talk to a doctor about any result that worries you.'),
            (Icons.lock_outline, 'Your data is yours',
                'Doctors only see the tests you share, for as long as you choose. You can delete your account and all its data at any time.'),
          ],
      };

  @override
  Widget build(BuildContext context) {
    if (_loading) return const Center(child: CircularProgressIndicator());
    if (_accepted) return widget.child;
    final theme = Theme.of(context);
    return Material(
      color: theme.colorScheme.surface,
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Before you start', style: theme.textTheme.headlineSmall),
                    const SizedBox(height: 16),
                    for (final (icon, title, text) in _points)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 14),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(icon, color: Colors.teal),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(title, style: theme.textTheme.titleMedium),
                                  Text(text, style: TextStyle(color: Colors.grey.shade800)),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    CheckboxListTile(
                      contentPadding: EdgeInsets.zero,
                      controlAffinity: ListTileControlAffinity.leading,
                      value: _ticked,
                      onChanged: _saving ? null : (v) => setState(() => _ticked = v ?? false),
                      title: const Text('I understand and agree'),
                    ),
                    if (_error != null) Text(_error!, style: TextStyle(color: Colors.red.shade700)),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        TextButton(onPressed: _saving ? null : _signOut, child: const Text('Sign out')),
                        const Spacer(),
                        FilledButton(
                          onPressed: _ticked && !_saving ? _accept : null,
                          child: Text(_saving ? 'Saving…' : 'Continue'),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// "Change password" button for patients and doctors.
class ChangePasswordButton extends StatelessWidget {
  final String role;

  const ChangePasswordButton({super.key, required this.role});

  @override
  Widget build(BuildContext context) {
    return OutlinedButton.icon(
      onPressed: () async {
        final message = await showDialog<String>(
          context: context,
          builder: (_) => _ChangePasswordDialog(role: role),
        );
        if (message != null && context.mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text(message), backgroundColor: Colors.teal),
          );
        }
      },
      icon: const Icon(Icons.password),
      label: const Text('Change password'),
    );
  }
}

class _ChangePasswordDialog extends StatefulWidget {
  final String role;

  const _ChangePasswordDialog({required this.role});

  @override
  State<_ChangePasswordDialog> createState() => _ChangePasswordDialogState();
}

class _ChangePasswordDialogState extends State<_ChangePasswordDialog> {
  final _formKey = GlobalKey<FormState>();
  final _current = TextEditingController();
  final _next = TextEditingController();
  final _repeat = TextEditingController();
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _current.dispose();
    _next.dispose();
    _repeat.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final path = widget.role == ApiService.rolePatient ? 'password' : 'auth/password';
      final response = await _roleRequest(
        widget.role,
        path,
        method: 'PUT',
        body: {'current_password': _current.text, 'new_password': _next.text},
      );
      if (mounted) Navigator.pop(context, '${response['message'] ?? 'Password changed.'}');
    } catch (e) {
      if (mounted) {
        setState(() {
          _saving = false;
          _error = _clean(e);
        });
      }
    }
  }

  Widget _field(TextEditingController c, String label, String? Function(String?) validator) => Padding(
        padding: const EdgeInsets.only(bottom: 12),
        child: TextFormField(
          controller: c,
          obscureText: true,
          enabled: !_saving,
          validator: validator,
          decoration: InputDecoration(labelText: label, border: const OutlineInputBorder()),
        ),
      );

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Change password'),
      content: SizedBox(
        width: 380,
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _field(_current, 'Current password', (v) => (v ?? '').isEmpty ? 'Required' : null),
              _field(_next, 'New password', (v) => (v ?? '').length < 8 ? 'At least 8 characters' : null),
              _field(_repeat, 'Repeat new password', (v) => v != _next.text ? 'Passwords do not match' : null),
              const Text('Other devices signed in to this account will be logged out.'),
              if (_error != null) ...[
                const SizedBox(height: 8),
                Text(_error!, style: TextStyle(color: Colors.red.shade700)),
              ],
            ],
          ),
        ),
      ),
      actions: [
        TextButton(onPressed: _saving ? null : () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(onPressed: _saving ? null : _save, child: Text(_saving ? 'Saving…' : 'Change')),
      ],
    );
  }
}

/// Asks for the password and the word DELETE, then deletes the patient's
/// account and everything in it, and signs out.
Future<void> showDeleteAccountDialog(BuildContext context) async {
  final deleted = await showDialog<bool>(context: context, builder: (_) => const _DeleteAccountDialog());
  if (deleted != true) return;
  await ApiService.clearSession();
  if (!context.mounted) return;
  ScaffoldMessenger.of(context).showSnackBar(
    const SnackBar(content: Text('Your account and all of its data have been deleted.')),
  );
  context.go('/login');
}

class _DeleteAccountDialog extends StatefulWidget {
  const _DeleteAccountDialog();

  @override
  State<_DeleteAccountDialog> createState() => _DeleteAccountDialogState();
}

class _DeleteAccountDialogState extends State<_DeleteAccountDialog> {
  final _password = TextEditingController();
  final _confirm = TextEditingController();
  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _password.dispose();
    _confirm.dispose();
    super.dispose();
  }

  bool get _ready => _confirm.text.trim() == 'DELETE' && _password.text.isNotEmpty;

  Future<void> _delete() async {
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await ApiService.patientRequest(
        'delete-account',
        method: 'POST',
        body: {'password': _password.text, 'confirm': 'DELETE'},
      );
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          _saving = false;
          _error = _clean(e);
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Delete your account?'),
      content: SizedBox(
        width: 400,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'This permanently deletes your profile, test results, reports, prescriptions, '
              'consultations and sharing. It cannot be undone.',
            ),
            const SizedBox(height: 16),
            TextField(
              controller: _password,
              obscureText: true,
              enabled: !_saving,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(labelText: 'Your password', border: OutlineInputBorder()),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _confirm,
              enabled: !_saving,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(labelText: 'Type DELETE to confirm', border: OutlineInputBorder()),
            ),
            if (_error != null) ...[
              const SizedBox(height: 8),
              Text(_error!, style: TextStyle(color: Colors.red.shade700)),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: _saving ? null : () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(
          style: FilledButton.styleFrom(backgroundColor: Colors.red.shade700),
          onPressed: _ready && !_saving ? _delete : null,
          child: Text(_saving ? 'Deleting…' : 'Delete forever'),
        ),
      ],
    );
  }
}
