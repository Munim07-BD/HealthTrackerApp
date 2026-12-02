import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'package:htrack26/core/services/api_service.dart';
import 'package:htrack26/core/utils/formatters.dart';
import 'package:htrack26/features/admin/presentation/widgets/admin_widgets.dart';
import 'package:htrack26/shared/widgets/portal_widgets.dart';

/// Admin accounts: add admins, deactivate or reactivate them.
class AdminAdminsPage extends StatefulWidget {
  const AdminAdminsPage({super.key});

  @override
  State<AdminAdminsPage> createState() => _AdminAdminsPageState();
}

class _AdminAdminsPageState extends State<AdminAdminsPage> {
  late Future<Map<String, dynamic>> _data = _load();

  Future<Map<String, dynamic>> _load() => ApiService.adminRequest('admins');

  void _reload() => setState(() => _data = _load());

  Future<void> _review(Map<String, dynamic> admin, String decision) async {
    final approved = decision == 'approve';
    final ok = await confirmAction(
      context,
      title: '${approved ? 'Approve' : 'Reject'} ${admin['full_name']}?',
      message: approved
          ? 'They will be able to sign in to the admin portal.'
          : 'They will be unable to sign in as an admin.',
      confirmLabel: approved ? 'Approve' : 'Reject',
      destructive: !approved,
    );
    if (!ok || !mounted) return;
    await runAdminAction(
      context,
      () => ApiService.adminRequest('admins/${admin['id']}/$decision', method: 'POST'),
      onDone: _reload,
    );
  }

  Future<void> _add() async {
    final created = await showDialog<bool>(context: context, builder: (_) => const _AddAdminDialog());
    if (created == true && mounted) {
      showSnack(context, 'Admin account created. Share the password with them securely.');
      _reload();
    }
  }

  Future<void> _setActive(Map<String, dynamic> admin, bool active) async {
    final ok = await confirmAction(
      context,
      title: active ? 'Reactivate ${admin['full_name']}?' : 'Deactivate ${admin['full_name']}?',
      message: active
          ? 'They can log in to the admin portal again.'
          : 'They are logged out at once and cannot log in to the admin portal.',
      confirmLabel: active ? 'Reactivate' : 'Deactivate',
      destructive: !active,
    );
    if (!ok || !mounted) return;
    await runAdminAction(
      context,
      () => ApiService.adminRequest(
        'admins/${admin['id']}/${active ? 'reactivate' : 'deactivate'}',
        method: 'POST',
      ),
      onDone: _reload,
    );
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _data,
      onRetry: _reload,
      builder: (context, data) {
        final admins = mapList(data['admins']);
        return ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Row(
              children: [
                const Expanded(
                  child: HintText(
                    'Admins can approve doctors, set prescription access hours and manage accounts. '
                    'At least one admin always stays active.',
                  ),
                ),
                const SizedBox(width: 12),
                if (data['can_review'] == true) FilledButton.icon(
                  onPressed: _add,
                  icon: const Icon(Icons.person_add_alt_1_outlined),
                  label: const Text('Add admin'),
                ),
              ],
            ),
            const SizedBox(height: 14),
            for (final admin in admins.where((admin) => admin['registration_status'] == 'pending'))
              Card(
                child: ListTile(
                  leading: const Icon(Icons.person_add_outlined),
                  title: Text('${admin['full_name']}'),
                  subtitle: Text('${admin['email']}\nRegistration awaiting approval'),
                  trailing: PopupMenuButton<String>(
                    tooltip: 'Review registration',
                    onSelected: (decision) => _review(admin, decision),
                    itemBuilder: (_) => const [
                      PopupMenuItem(value: 'approve', child: Text('Approve')),
                      PopupMenuItem(value: 'reject', child: Text('Reject')),
                    ],
                  ),
                ),
              ),
            for (final admin in admins.where((admin) => admin['registration_status'] != 'pending'))
              Card(
                color: Colors.white,
                elevation: 0,
                margin: const EdgeInsets.only(bottom: 8),
                child: ListTile(
                  leading: InitialsAvatar(admin['full_name']),
                  title: Text(
                    '${admin['full_name']}${admin['is_you'] == true ? ' (you)' : ''}',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                  ),
                  subtitle: Text(
                    '${admin['email']}\n'
                    'Last login: ${admin['last_login_at'] == null ? 'never' : Fmt.dateTime(admin['last_login_at'])}',
                  ),
                  isThreeLine: true,
                  trailing: Wrap(
                    crossAxisAlignment: WrapCrossAlignment.center,
                    spacing: 6,
                    children: [
                      StatusChip.auto(admin['registration_status'] as String? ??
                          (admin['is_active'] == true ? 'active' : 'inactive')),
                      if (admin['is_you'] != true && admin['registration_status'] == null)
                        PopupMenuButton<bool>(
                          tooltip: 'Actions',
                          onSelected: (active) => _setActive(admin, active),
                          itemBuilder: (_) => [
                            if (admin['is_active'] == true)
                              const PopupMenuItem(value: false, child: Text('Deactivate'))
                            else
                              const PopupMenuItem(value: true, child: Text('Reactivate')),
                          ],
                        ),
                    ],
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}

class _AddAdminDialog extends StatefulWidget {
  const _AddAdminDialog();

  @override
  State<_AddAdminDialog> createState() => _AddAdminDialogState();
}

class _AddAdminDialogState extends State<_AddAdminDialog> {
  final _formKey = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _email = TextEditingController();
  final _password = TextEditingController();
  bool _saving = false;
  bool _obscure = true;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _email.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await ApiService.adminRequest(
        'admins',
        method: 'POST',
        body: {'full_name': _name.text.trim(), 'email': _email.text.trim(), 'password': _password.text},
      );
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          _saving = false;
          _error = Fmt.errorText(e);
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Add an admin'),
      content: SizedBox(
        width: 420,
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextFormField(
                controller: _name,
                enabled: !_saving,
                decoration: const InputDecoration(labelText: 'Full name', border: OutlineInputBorder()),
                validator: (v) => (v?.trim().length ?? 0) < 2 ? 'Enter their full name.' : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _email,
                enabled: !_saving,
                keyboardType: TextInputType.emailAddress,
                decoration: const InputDecoration(labelText: 'Email address', border: OutlineInputBorder()),
                validator: (v) => RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(v?.trim() ?? '')
                    ? null
                    : 'Enter a valid email address.',
              ),
              const SizedBox(height: 12),
              TextFormField(
                controller: _password,
                enabled: !_saving,
                obscureText: _obscure,
                decoration: InputDecoration(
                  labelText: 'First password (at least 8 characters)',
                  border: const OutlineInputBorder(),
                  suffixIcon: IconButton(
                    icon: Icon(_obscure ? Icons.visibility_off : Icons.visibility),
                    onPressed: () => setState(() => _obscure = !_obscure),
                  ),
                ),
                validator: (v) => (v?.length ?? 0) < 8 ? 'Use at least 8 characters.' : null,
              ),
              const SizedBox(height: 8),
              const HintText('Ask them to change this password from My Account after their first login.'),
              if (_error != null) ...[
                const SizedBox(height: 8),
                Text(_error!, style: TextStyle(color: Colors.red.shade700)),
              ],
            ],
          ),
        ),
      ),
      actions: [
        TextButton(onPressed: _saving ? null : () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(
          onPressed: _saving ? null : _save,
          child: _saving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                )
              : const Text('Create admin'),
        ),
      ],
    );
  }
}

/// The logged-in admin's own account: details, password change and log out.
class AdminAccountPage extends StatefulWidget {
  const AdminAccountPage({super.key});

  @override
  State<AdminAccountPage> createState() => _AdminAccountPageState();
}

class _AdminAccountPageState extends State<AdminAccountPage> {
  final _formKey = GlobalKey<FormState>();
  final _current = TextEditingController();
  final _new = TextEditingController();
  final _repeat = TextEditingController();
  late Future<Map<String, dynamic>> _me = _load();
  bool _saving = false;

  Future<Map<String, dynamic>> _load() async {
    final response = await ApiService.adminRequest('auth/me');
    return Map<String, dynamic>.from(response['admin'] as Map);
  }

  @override
  void dispose() {
    _current.dispose();
    _new.dispose();
    _repeat.dispose();
    super.dispose();
  }

  Future<void> _changePassword() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final response = await ApiService.adminRequest(
        'auth/password',
        method: 'PUT',
        body: {'current_password': _current.text, 'new_password': _new.text},
      );
      if (!mounted) return;
      _formKey.currentState!.reset();
      _current.clear();
      _new.clear();
      _repeat.clear();
      showSnack(context, '${response['message']}');
    } catch (e) {
      if (mounted) showSnack(context, Fmt.errorText(e), isError: true);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _logout() async {
    try {
      await ApiService.logout();
    } catch (_) {}
    if (mounted) context.go('/login');
  }

  Widget _password(TextEditingController controller, String label, String? Function(String?) validator) {
    return TextFormField(
      controller: controller,
      enabled: !_saving,
      obscureText: true,
      decoration: InputDecoration(labelText: label, border: const OutlineInputBorder()),
      validator: validator,
    );
  }

  @override
  Widget build(BuildContext context) {
    return AsyncBody<Map<String, dynamic>>(
      future: _me,
      onRetry: () => setState(() => _me = _load()),
      builder: (context, me) => ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Row(
            children: [
              InitialsAvatar(me['full_name'], radius: 28),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('${me['full_name']}', style: const TextStyle(fontSize: 21, fontWeight: FontWeight.bold)),
                    Text('Admin · ${me['email']}'),
                  ],
                ),
              ),
            ],
          ),
          const SectionLabel('Session'),
          InfoCard({'This login expires': Fmt.dateTime(me['expires_at'])}),
          const SectionLabel('Change password'),
          Card(
            color: Colors.white,
            elevation: 0,
            margin: EdgeInsets.zero,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Form(
                key: _formKey,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    _password(_current, 'Current password', (v) => (v ?? '').isEmpty ? 'Enter your current password.' : null),
                    const SizedBox(height: 12),
                    _password(_new, 'New password (at least 8 characters)',
                        (v) => (v?.length ?? 0) < 8 ? 'Use at least 8 characters.' : null),
                    const SizedBox(height: 12),
                    _password(_repeat, 'Repeat new password',
                        (v) => v != _new.text ? 'Passwords do not match.' : null),
                    const SizedBox(height: 8),
                    const HintText('Changing your password logs you out on every other device.'),
                    const SizedBox(height: 12),
                    Align(
                      alignment: Alignment.centerRight,
                      child: FilledButton(
                        onPressed: _saving ? null : _changePassword,
                        child: const Text('Change password'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 20),
          OutlinedButton.icon(
            onPressed: _logout,
            icon: const Icon(Icons.logout),
            label: const Text('Log out'),
          ),
        ],
      ),
    );
  }
}
