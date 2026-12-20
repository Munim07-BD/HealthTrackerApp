import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';

import 'package:htrack26/core/services/api_service.dart';

class AuthPage extends StatefulWidget {
  const AuthPage({super.key});

  @override
  State<AuthPage> createState() => _AuthPageState();
}

class _AuthPageState extends State<AuthPage> {
  bool isLogin = true;
  String role = ApiService.rolePatient;
  bool get isDoctor => role == ApiService.roleDoctor;
  bool get isAdmin => role == ApiService.roleAdmin;

  /// Doctors and admins sign in with an email address.
  bool get usesEmail => isDoctor || isAdmin;
  bool obscurePassword = true;
  bool obscureConfirmPassword = true;
  bool isSubmitting = false;

  // Used if the backend can't be reached for the list.
  static const _fallbackSpecialties = ['General medicine', 'Other'];
  List<String> specialties = _fallbackSpecialties;
  String? specialty;

  final _formKey = GlobalKey<FormState>();

  final _nameController = TextEditingController();
  final _emailController = TextEditingController();
  final _phoneController = TextEditingController();
  final _patientCodeController = TextEditingController();
  final _licenceController = TextEditingController();
  final _passwordController = TextEditingController();
  final _confirmPasswordController = TextEditingController();

  @override
  void initState() {
    super.initState();
    ApiService.getSpecialties().then((list) {
      if (mounted && list.isNotEmpty) setState(() => specialties = list);
    }).catchError((_) {});
  }

  @override
  void dispose() {
    _nameController.dispose();
    _emailController.dispose();
    _phoneController.dispose();
    _patientCodeController.dispose();
    _licenceController.dispose();
    _passwordController.dispose();
    _confirmPasswordController.dispose();
    super.dispose();
  }

  Future<void> _submitDoctor() async {
    if (isLogin) {
      final response = await ApiService.loginDoctor(
        email: _emailController.text.trim(),
        password: _passwordController.text,
      );
      await ApiService.saveSession(response);
      if (!mounted) return;
      final doctor = response['doctor'] is Map ? response['doctor'] as Map : {};
      final verified = doctor['verification_status'] == 'approved';
      _showMessage(
        verified
            ? 'Welcome, ${doctor['full_name'] ?? 'Doctor'}!'
            : 'Your account is still being verified.',
      );
      if (!context.mounted) return;
      context.go('/doctor');
      return;
    }

    await ApiService.registerDoctorAccount(
      fullName: _nameController.text.trim(),
      email: _emailController.text.trim(),
      phone: _phoneController.text.trim(),
      specialty: specialty!,
      licenceNumber: _licenceController.text.trim(),
      password: _passwordController.text,
    );
    if (!mounted) return;

    setState(() {
      isLogin = true;
      _passwordController.clear();
      _confirmPasswordController.clear();
      obscurePassword = true;
      obscureConfirmPassword = true;
    });

    await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Doctor account created'),
        content: Text(
          'An admin will verify your licence before you can see any patient data.\n\n'
          'You can log in now with ${_emailController.text.trim()} to check your status.',
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Continue to login'),
          ),
        ],
      ),
    );
  }

  Future<void> _submitAdmin() async {
    if (!isLogin) {
      final response = await ApiService.registerAdmin(
        fullName: _nameController.text.trim(),
        email: _emailController.text.trim(),
        password: _passwordController.text,
      );
      if (!mounted) return;
      setState(() {
        isLogin = true;
        _passwordController.clear();
        _confirmPasswordController.clear();
        obscurePassword = true;
        obscureConfirmPassword = true;
      });
      _showMessage(response['pending'] == true
          ? 'Registration submitted. You can sign in after the first admin approves it.'
          : 'Admin account created. You can now sign in.');
      return;
    }
    final response = await ApiService.loginAdmin(
      email: _emailController.text.trim(),
      password: _passwordController.text,
    );
    await ApiService.saveSession(response);
    if (!mounted) return;
    final admin = response['admin'] is Map ? response['admin'] as Map : {};
    _showMessage('Welcome, ${admin['full_name'] ?? 'Admin'}!');
    if (!context.mounted) return;
    context.go('/admin');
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

  String _errorMessage(Object error) {
    final message = error.toString();
    return message.replaceFirst('Exception: ', '');
  }

  Future<void> _submit() async {
    if (isSubmitting) return;
    if (!_formKey.currentState!.validate()) return;

    setState(() => isSubmitting = true);

    try {
      if (isAdmin) {
        await _submitAdmin();
      } else if (isDoctor) {
        await _submitDoctor();
      } else if (isLogin) {
        final response = await ApiService.loginPatient(
          patientCode: _patientCodeController.text.trim(),
          password: _passwordController.text,
        );

        // Save the authenticated session for future API requests.
        await ApiService.saveSession(response);

        if (!mounted) return;

        final patient = response['patient'];
        final patientName = patient is Map
            ? patient['full_name']?.toString() ?? 'Patient'
            : 'Patient';

        _showMessage('Welcome, $patientName!');

        if (!context.mounted) return;
        context.go('/');
      } else {
        final response = await ApiService.registerPatientAccount(
          fullName: _nameController.text.trim(),
          email: _emailController.text.trim(),
          phone: _phoneController.text.trim(),
          password: _passwordController.text,
        );

        if (!mounted) return;

        final patient = response['patient'];
        final patientCode = patient is Map
            ? patient['patient_code']?.toString() ?? ''
            : '';

        if (patientCode.isEmpty) {
          _showMessage(
            'Account created, but the Patient ID was not returned.',
            isError: true,
          );
          return;
        }

        _patientCodeController.text = patientCode;

        setState(() {
          isLogin = true;
          _passwordController.clear();
          _confirmPasswordController.clear();
          obscurePassword = true;
          obscureConfirmPassword = true;
        });

        _formKey.currentState?.reset();

        await showDialog<void>(
          context: context,
          barrierDismissible: false,
          builder: (dialogContext) {
            return AlertDialog(
              title: const Text('Registration successful'),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Your Htrack26 account has been created. '
                    'Please save your Patient ID.',
                  ),
                  const SizedBox(height: 16),
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: Colors.teal.withValues(alpha: 0.08),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: SelectableText(
                      patientCode,
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.bold,
                        color: Colors.teal,
                        letterSpacing: 1,
                      ),
                    ),
                  ),
                ],
              ),
              actions: [
                FilledButton(
                  onPressed: () => Navigator.pop(dialogContext),
                  child: const Text('Continue to login'),
                ),
              ],
            );
          },
        );
      }
    } catch (error) {
      _showMessage(_errorMessage(error), isError: true);
    } finally {
      if (mounted) {
        setState(() => isSubmitting = false);
      }
    }
  }

  InputDecoration _decoration(String label, IconData icon, {Widget? suffix}) {
    return InputDecoration(
      labelText: label,
      prefixIcon: Icon(icon),
      suffixIcon: suffix,
      filled: true,
      fillColor: const Color(0xFFF7FAFA),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: BorderSide.none,
      ),
    );
  }

  String? _required(String? value, String label) {
    if (value == null || value.trim().isEmpty) {
      return '$label is required.';
    }
    return null;
  }

  Widget _field({
    required TextEditingController controller,
    required String label,
    required IconData icon,
    TextInputType keyboardType = TextInputType.text,
    String? Function(String?)? validator,
    bool obscure = false,
    Widget? suffix,
  }) {
    return TextFormField(
      controller: controller,
      keyboardType: keyboardType,
      obscureText: obscure,
      validator: validator,
      enabled: !isSubmitting,
      decoration: _decoration(label, icon, suffix: suffix),
    );
  }

  void _changeMode(bool login) {
    if (isSubmitting) return;

    setState(() {
      isLogin = login;
      obscurePassword = true;
      obscureConfirmPassword = true;
    });

    _formKey.currentState?.reset();
  }

  void _changeRole(String newRole) {
    if (isSubmitting) return;
    setState(() {
      role = newRole;
    });
    _formKey.currentState?.reset();
  }

  String? _validateEmail(String? value, {required bool required}) {
    final text = value?.trim() ?? '';
    if (text.isEmpty) return required ? 'Email address is required.' : null;
    if (!RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(text)) {
      return 'Enter a valid email address.';
    }
    return null;
  }

  String get _subtitle {
    if (isAdmin) {
      return isLogin
          ? 'Admin portal. Sign in with your admin email.'
          : 'Create an admin account. After the first account, registrations require approval.';
    }
    if (isLogin) {
      return isDoctor
          ? 'Doctor portal. Sign in with your email.'
          : 'Welcome back. Sign in to your account.';
    }
    return isDoctor
        ? 'Create your doctor account. Doctors are verified before they can see any data.'
        : 'Create your patient account.';
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF7FAFA),
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 460),
              child: Card(
                color: Colors.white,
                elevation: 2,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(20),
                ),
                child: Padding(
                  padding: const EdgeInsets.all(28),
                  child: Form(
                    key: _formKey,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        const Icon(
                          Icons.health_and_safety_outlined,
                          color: Colors.teal,
                          size: 58,
                        ),
                        const SizedBox(height: 12),
                        const Text(
                          'Htrack26',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 30,
                            fontWeight: FontWeight.bold,
                            color: Colors.teal,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          _subtitle,
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            color: Colors.grey.shade700,
                            fontSize: 14,
                          ),
                        ),
                        const SizedBox(height: 24),

                        Text(
                          'I am a',
                          style: TextStyle(
                            fontWeight: FontWeight.w600,
                            color: Colors.grey.shade800,
                          ),
                        ),
                        const SizedBox(height: 8),
                        SegmentedButton<String>(
                          direction: Axis.vertical,
                          segments: const [
                            ButtonSegment(
                              value: ApiService.rolePatient,
                              label: Text('Patient'),
                              icon: Icon(Icons.person_outline),
                            ),
                            ButtonSegment(
                              value: ApiService.roleDoctor,
                              label: Text('Doctor'),
                              icon: Icon(Icons.medical_services_outlined),
                            ),
                            ButtonSegment(
                              value: ApiService.roleAdmin,
                              label: Text('Admin'),
                              icon: Icon(Icons.admin_panel_settings_outlined),
                            ),
                          ],
                          selected: {role},
                          showSelectedIcon: false,
                          onSelectionChanged: (selection) {
                            _changeRole(selection.first);
                          },
                        ),
                        const SizedBox(height: 16),

                        SegmentedButton<bool>(
                          segments: const [
                            ButtonSegment(
                              value: true,
                              label: Text('Login'),
                              icon: Icon(Icons.login),
                            ),
                            ButtonSegment(
                              value: false,
                              label: Text('Register'),
                              icon: Icon(Icons.person_add_outlined),
                            ),
                          ],
                          selected: {isLogin},
                          onSelectionChanged: (selection) {
                            _changeMode(selection.first);
                          },
                        ),

                        const SizedBox(height: 24),

                        if (!isLogin) ...[
                          _field(
                            controller: _nameController,
                            label: 'Full name',
                            icon: Icons.person_outline,
                            validator: (value) => _required(value, 'Full name'),
                          ),
                          const SizedBox(height: 16),
                          _field(
                            controller: _emailController,
                            label: usesEmail
                                ? 'Email address'
                                : 'Email address (optional)',
                            icon: Icons.email_outlined,
                            keyboardType: TextInputType.emailAddress,
                            validator: (value) =>
                                _validateEmail(value, required: usesEmail),
                          ),
                          const SizedBox(height: 16),
                          if (!isAdmin)
                            _field(
                              controller: _phoneController,
                              label: 'Phone number (optional)',
                              icon: Icons.phone_outlined,
                              keyboardType: TextInputType.phone,
                            ),
                          const SizedBox(height: 16),
                          if (isDoctor) ...[
                            DropdownButtonFormField<String>(
                              initialValue: specialty,
                              isExpanded: true,
                              decoration: _decoration(
                                'Specialty',
                                Icons.local_hospital_outlined,
                              ),
                              items: [
                                for (final s in specialties)
                                  DropdownMenuItem(value: s, child: Text(s)),
                              ],
                              validator: (value) => value == null
                                  ? 'Choose your specialty.'
                                  : null,
                              onChanged: isSubmitting
                                  ? null
                                  : (value) =>
                                      setState(() => specialty = value),
                            ),
                            const SizedBox(height: 16),
                            _field(
                              controller: _licenceController,
                              label: 'Medical licence number',
                              icon: Icons.verified_outlined,
                              validator: (value) {
                                if ((value?.trim().length ?? 0) < 3) {
                                  return 'Enter your licence number.';
                                }
                                return null;
                              },
                            ),
                            const SizedBox(height: 16),
                          ],
                        ],

                        if (isLogin && usesEmail)
                          _field(
                            controller: _emailController,
                            label: 'Email address',
                            icon: Icons.email_outlined,
                            keyboardType: TextInputType.emailAddress,
                            validator: (value) =>
                                _validateEmail(value, required: true),
                          ),

                        if (isLogin && !usesEmail)
                          _field(
                            controller: _patientCodeController,
                            label: 'Patient ID (e.g. HT26-01)',
                            icon: Icons.badge_outlined,
                            validator: (value) =>
                                _required(value, 'Patient ID'),
                          ),

                        const SizedBox(height: 16),

                        _field(
                          controller: _passwordController,
                          label: 'Password',
                          icon: Icons.lock_outline,
                          obscure: obscurePassword,
                          validator: (value) {
                            if (value == null || value.isEmpty) {
                              return 'Password is required.';
                            }
                            if (!isLogin && value.length < 8) {
                              return 'Password must be at least 8 characters.';
                            }
                            return null;
                          },
                          suffix: IconButton(
                            icon: Icon(
                              obscurePassword
                                  ? Icons.visibility_off
                                  : Icons.visibility,
                            ),
                            onPressed: () {
                              setState(() {
                                obscurePassword = !obscurePassword;
                              });
                            },
                          ),
                        ),

                        if (!isLogin) ...[
                          const SizedBox(height: 16),
                          _field(
                            controller: _confirmPasswordController,
                            label: 'Confirm password',
                            icon: Icons.lock_reset_outlined,
                            obscure: obscureConfirmPassword,
                            validator: (value) {
                              if (value == null || value.isEmpty) {
                                return 'Please confirm your password.';
                              }
                              if (value != _passwordController.text) {
                                return 'Passwords do not match.';
                              }
                              return null;
                            },
                            suffix: IconButton(
                              icon: Icon(
                                obscureConfirmPassword
                                    ? Icons.visibility_off
                                    : Icons.visibility,
                              ),
                              onPressed: () {
                                setState(() {
                                  obscureConfirmPassword =
                                      !obscureConfirmPassword;
                                });
                              },
                            ),
                          ),
                        ],

                        const SizedBox(height: 24),

                        SizedBox(
                          height: 52,
                          child: FilledButton(
                            onPressed: isSubmitting ? null : _submit,
                            style: FilledButton.styleFrom(
                              backgroundColor: Colors.teal,
                              shape: RoundedRectangleBorder(
                                borderRadius: BorderRadius.circular(12),
                              ),
                            ),
                            child: isSubmitting
                                ? const SizedBox(
                                    height: 22,
                                    width: 22,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: Colors.white,
                                    ),
                                  )
                                : Text(
                                    isLogin ? 'Login' : 'Create account',
                                    style: const TextStyle(
                                      fontSize: 16,
                                      fontWeight: FontWeight.bold,
                                    ),
                                  ),
                          ),
                        ),

                        const SizedBox(height: 16),

                        if (!isAdmin)
                          TextButton(
                            onPressed: isSubmitting
                                ? null
                                : () => _changeMode(!isLogin),
                            child: Text(
                              isLogin
                                  ? 'New ${isDoctor ? 'doctor' : 'patient'}? Create an account'
                                  : 'Already registered? Login',
                              style: const TextStyle(color: Colors.teal),
                            ),
                          ),

                        const SizedBox(height: 8),
                        Text(
                          'Your healthcare information, organized in one place.',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 12,
                            color: Colors.grey.shade600,
                          ),
                        ),
                      ],
                    ),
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
