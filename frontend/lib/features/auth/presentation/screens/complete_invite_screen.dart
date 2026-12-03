import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/constants/app_colors.dart';
import '../providers/auth_provider.dart';

class CompleteInviteScreen extends StatefulWidget {
  final VoidCallback onCompleted;

  const CompleteInviteScreen({super.key, required this.onCompleted});

  @override
  State<CompleteInviteScreen> createState() => _CompleteInviteScreenState();
}

class _CompleteInviteScreenState extends State<CompleteInviteScreen> {
  final _formKey = GlobalKey<FormState>();
  final _firstNameController = TextEditingController();
  final _lastNameController = TextEditingController();
  final _passwordController = TextEditingController();
  final _confirmPasswordController = TextEditingController();

  @override
  void dispose() {
    _firstNameController.dispose();
    _lastNameController.dispose();
    _passwordController.dispose();
    _confirmPasswordController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    final auth = context.read<AuthProvider>();
    final profileUpdated = await auth.updateProfile(
      firstName: _firstNameController.text,
      lastName: _lastNameController.text,
    );
    if (!profileUpdated || !mounted) {
      if (mounted) _showError(auth.errorMessage);
      return;
    }

    final passwordUpdated = await auth.updatePassword(_passwordController.text);
    if (!passwordUpdated || !mounted) {
      if (mounted) _showError(auth.errorMessage);
      return;
    }
    widget.onCompleted();
  }

  void _showError(String? message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message ?? 'No se pudo completar la cuenta. Inténtalo otra vez.'),
        backgroundColor: AppColors.error,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    return Scaffold(
      appBar: AppBar(title: const Text('Completa tu cuenta')),
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 440),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(28),
                child: Form(
                  key: _formKey,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(
                        Icons.verified_user_outlined,
                        color: AppColors.primary,
                        size: 48,
                      ),
                      const SizedBox(height: 12),
                      Text(
                        'Ya casi estás en ForgiaLab',
                        textAlign: TextAlign.center,
                        style: Theme.of(context).textTheme.headlineSmall,
                      ),
                      const SizedBox(height: 8),
                      const Text(
                        'Completa tu perfil y crea una contraseña para aceptar la invitación de tu entrenador.',
                        textAlign: TextAlign.center,
                      ),
                      const SizedBox(height: 24),
                      TextFormField(
                        controller: _firstNameController,
                        decoration: const InputDecoration(labelText: 'Nombre'),
                        validator: (value) => value == null || value.trim().isEmpty
                            ? 'Ingresa tu nombre'
                            : null,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _lastNameController,
                        decoration: const InputDecoration(labelText: 'Apellido'),
                        validator: (value) => value == null || value.trim().isEmpty
                            ? 'Ingresa tu apellido'
                            : null,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _passwordController,
                        obscureText: true,
                        decoration: const InputDecoration(
                          labelText: 'Contraseña (mínimo 8 caracteres)',
                        ),
                        validator: (value) => value == null || value.length < 8
                            ? 'La contraseña debe tener al menos 8 caracteres'
                            : null,
                      ),
                      const SizedBox(height: 12),
                      TextFormField(
                        controller: _confirmPasswordController,
                        obscureText: true,
                        decoration: const InputDecoration(
                          labelText: 'Confirmar contraseña',
                        ),
                        validator: (value) =>
                            value != _passwordController.text
                                ? 'Las contraseñas no coinciden'
                                : null,
                      ),
                      const SizedBox(height: 24),
                      FilledButton(
                        onPressed: auth.isActionLoading ? null : _submit,
                        child: auth.isActionLoading
                            ? const SizedBox(
                                width: 20,
                                height: 20,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Text('Completar cuenta'),
                      ),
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
