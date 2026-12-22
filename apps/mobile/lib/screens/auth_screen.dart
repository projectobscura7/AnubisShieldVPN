import 'package:flutter/material.dart';

import '../services/api_client.dart';

class AuthScreen extends StatefulWidget {
  const AuthScreen({
    super.key,
    required this.onSignIn,
    required this.onSignUp,
    required this.onAuthenticatedWithToken,
    this.onAuthenticated,
  });

  final Future<String> Function(String email, String password) onSignIn;
  final Future<String> Function(String email, String password) onSignUp;
  final Future<void> Function(String token) onAuthenticatedWithToken;
  final VoidCallback? onAuthenticated;

  @override
  State<AuthScreen> createState() => _AuthScreenState();
}

class _AuthScreenState extends State<AuthScreen> with SingleTickerProviderStateMixin {
  late final TabController _tabController;

  final _signInKey = GlobalKey<FormState>();
  final _signUpKey = GlobalKey<FormState>();

  final TextEditingController _emailController = TextEditingController();
  final TextEditingController _passwordController = TextEditingController();
  final TextEditingController _nameController = TextEditingController();
  final TextEditingController _createEmailController = TextEditingController();
  final TextEditingController _createPasswordController = TextEditingController();

  bool _isSubmitting = false;
  String? _errorText;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    _nameController.dispose();
    _createEmailController.dispose();
    _createPasswordController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Container(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [Color(0xFF0D1117), Color(0xFF101520)],
          ),
        ),
        child: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  // Logo area
                  const SizedBox(height: 20),
                  Container(
                    width: 64,
                    height: 64,
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(16),
                      gradient: const LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: [Color(0xFF00E5A0), Color(0xFF00B37A)],
                      ),
                      boxShadow: [
                        BoxShadow(
                          color: const Color(0xFF00E5A0).withValues(alpha: 0.3),
                          blurRadius: 24,
                          offset: const Offset(0, 8),
                        ),
                      ],
                    ),
                    child: const Center(
                      child: Text(
                        'A',
                        style: TextStyle(
                          fontSize: 28,
                          fontWeight: FontWeight.w800,
                          color: Color(0xFF0A0A0A),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  Text(
                    'AnubisShield VPN',
                    style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                          fontWeight: FontWeight.w800,
                          letterSpacing: 0.3,
                        ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    'Secure Command Center',
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                          color: const Color(0xFF8B949E),
                          fontSize: 14,
                        ),
                  ),
                  const SizedBox(height: 32),

                  // Auth card
                  Container(
                    constraints: const BoxConstraints(maxWidth: 440),
                    padding: const EdgeInsets.fromLTRB(10, 10, 10, 20),
                    decoration: BoxDecoration(
                      color: const Color(0xFF161B22),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: const Color(0xFF30363D)),
                    ),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        // Tab pills
                        Container(
                          height: 44,
                          decoration: BoxDecoration(
                            color: const Color(0xFF0D1117),
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: TabBar(
                            controller: _tabController,
                            dividerColor: Colors.transparent,
                            indicator: BoxDecoration(
                              color: const Color(0xFF1C2129),
                              borderRadius: BorderRadius.circular(12),
                              border: Border.all(color: const Color(0xFF00E5A0).withValues(alpha: 0.25)),
                            ),
                            indicatorSize: TabBarIndicatorSize.tab,
                            labelColor: const Color(0xFF00E5A0),
                            unselectedLabelColor: const Color(0xFF8B949E),
                            labelStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
                            unselectedLabelStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w500),
                            tabs: const [
                              Tab(text: 'Sign In'),
                              Tab(text: 'Create Account'),
                            ],
                          ),
                        ),
                        const SizedBox(height: 16),

                        // Forms
                        SizedBox(
                          height: 380,
                          child: AnimatedSwitcher(
                            duration: const Duration(milliseconds: 260),
                            switchInCurve: Curves.easeOut,
                            switchOutCurve: Curves.easeIn,
                            child: TabBarView(
                              controller: _tabController,
                              children: [
                                _signInForm(),
                                _signUpForm(),
                              ],
                            ),
                          ),
                        ),

                        // Error
                        if (_errorText != null)
                          Padding(
                            padding: const EdgeInsets.only(top: 8),
                            child: Container(
                              width: double.infinity,
                              padding: const EdgeInsets.all(12),
                              decoration: BoxDecoration(
                                color: const Color(0xFFFF6B6B).withValues(alpha: 0.06),
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(
                                  color: const Color(0xFFFF6B6B).withValues(alpha: 0.2),
                                ),
                              ),
                              child: Row(
                                children: [
                                  const Icon(Icons.error_outline, color: Color(0xFFFF6B6B), size: 18),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: Text(
                                      _errorText!,
                                      style: const TextStyle(
                                        color: Color(0xFFFF6B6B),
                                        fontSize: 13,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 24),
                  Text(
                    'AnubisShield VPN · Wave 1 Beta',
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: const Color(0xFF484F58),
                        ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _signInForm() {
    return Form(
      key: _signInKey,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildLabel('Email'),
          const SizedBox(height: 6),
          _buildInput(_emailController, 'Enter your email', TextInputType.emailAddress,
              [AutofillHints.username, AutofillHints.email]),
          const SizedBox(height: 16),
          _buildLabel('Password'),
          const SizedBox(height: 6),
          _buildInput(_passwordController, 'Enter your password', TextInputType.text,
              [AutofillHints.password], obscure: true),
          const SizedBox(height: 24),
          SizedBox(
            width: double.infinity,
            child: _buildButton('Authenticate', _isSubmitting ? 'Signing in...' : null, () => _submit('signIn')),
          ),
        ],
      ),
    );
  }

  Widget _signUpForm() {
    return Form(
      key: _signUpKey,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _buildLabel('Display Name'),
          const SizedBox(height: 6),
          _buildInput(_nameController, 'Your name', TextInputType.text, null),
          const SizedBox(height: 16),
          _buildLabel('Email'),
          const SizedBox(height: 6),
          _buildInput(_createEmailController, 'Enter your email', TextInputType.emailAddress,
              [AutofillHints.email]),
          const SizedBox(height: 16),
          _buildLabel('Password'),
          const SizedBox(height: 6),
          _buildInput(_createPasswordController, 'Choose a password', TextInputType.text,
              [AutofillHints.newPassword], obscure: true),
          const SizedBox(height: 24),
          SizedBox(
            width: double.infinity,
            child: _buildButton('Create Account', _isSubmitting ? 'Creating...' : null, () => _submit('signUp')),
          ),
        ],
      ),
    );
  }

  Widget _buildLabel(String text) {
    return Text(
      text.toUpperCase(),
      style: const TextStyle(
        fontSize: 11,
        fontWeight: FontWeight.w700,
        letterSpacing: 0.8,
        color: Color(0xFF8B949E),
      ),
    );
  }

  Widget _buildInput(TextEditingController controller, String hint, TextInputType keyboardType,
      List<String>? autofillHints, {bool obscure = false}) {
    return TextFormField(
      controller: controller,
      obscureText: obscure,
      keyboardType: keyboardType,
      autofillHints: autofillHints,
      style: const TextStyle(fontSize: 15, color: Color(0xFFE6EDF3)),
      decoration: InputDecoration(
        hintText: hint,
        hintStyle: const TextStyle(color: Color(0xFF484F58), fontSize: 14),
        filled: true,
        fillColor: const Color(0xFF0D1117),
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Color(0xFF30363D)),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Color(0xFF30363D)),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Color(0xFF00E5A0), width: 1.4),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Color(0xFFFF6B6B)),
        ),
      ),
      validator: (value) {
        if (controller == _emailController || controller == _createEmailController) {
          if (value == null || value.trim().isEmpty) return 'Email is required';
          if (!value.contains('@')) return 'Enter a valid email';
        }
        if (controller == _passwordController || controller == _createPasswordController) {
          if (value == null || value.length < 6) return 'At least 6 characters';
        }
        if (controller == _nameController) {
          if (value == null || value.trim().length < 2) return 'Enter your name';
        }
        return null;
      },
    );
  }

  Widget _buildButton(String label, String? loadingText, VoidCallback onPressed) {
    return Semantics(
      button: true,
      label: label,
      child: Container(
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(12),
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: _isSubmitting
                ? [const Color(0xFF30363D), const Color(0xFF21262D)]
                : [const Color(0xFF00E5A0), const Color(0xFF00B37A)],
          ),
        ),
        child: Material(
          color: Colors.transparent,
          child: InkWell(
            onTap: _isSubmitting ? null : onPressed,
            borderRadius: BorderRadius.circular(12),
            child: Container(
              padding: const EdgeInsets.symmetric(vertical: 15),
              alignment: Alignment.center,
              child: Text(
                _isSubmitting && loadingText != null ? loadingText : label,
                style: TextStyle(
                  fontSize: 15,
                  fontWeight: FontWeight.w700,
                  color: _isSubmitting ? const Color(0xFF8B949E) : const Color(0xFF0A0A0A),
                  letterSpacing: 0.3,
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _submit(String mode) async {
    final formKey = mode == 'signIn' ? _signInKey : _signUpKey;
    if (!(formKey.currentState?.validate() ?? false)) return;

    setState(() {
      _isSubmitting = true;
      _errorText = null;
    });

    try {
      final token = mode == 'signIn'
          ? await widget.onSignIn(
              _emailController.text.trim(),
              _passwordController.text,
            )
          : await widget.onSignUp(
              _createEmailController.text.trim(),
              _createPasswordController.text,
            );

      if (!mounted) return;
      await widget.onAuthenticatedWithToken(token);
      widget.onAuthenticated?.call();
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _errorText = _mapAuthError(error);
      });
    }

    if (!mounted) return;
    setState(() {
      _isSubmitting = false;
    });
  }

  String _mapAuthError(Object error) {
    if (error is ApiRequestException) {
      final status = error.statusCode;
      if (status == 401) return 'Invalid email or password. Please try again.';
      if (status == 409) return 'This email is already registered. Please sign in instead.';
      if (status == 422) return 'Please check the form fields and try again.';
      return error.message;
    }
    return 'Unable to connect. Is the VPN service running?';
  }
}
