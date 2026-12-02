import 'user_model.dart';

enum RegistrationStatus { authenticated, emailConfirmationRequired }

class RegistrationResult {
  final RegistrationStatus status;
  final UserModel user;
  final String? message;

  const RegistrationResult({
    required this.status,
    required this.user,
    this.message,
  });
}
