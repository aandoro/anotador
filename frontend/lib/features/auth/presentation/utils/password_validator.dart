const String passwordPolicyHint =
    'Mínimo 8 caracteres, una mayúscula, una minúscula, un número y un signo (ej. !@#\$%).';

String? validateStrongPassword(String? value) {
  if (value == null || value.isEmpty) {
    return 'Ingresa una contraseña';
  }
  final length = value.runes.length;
  if (length < 8 || length > 128) {
    return 'La contraseña debe tener entre 8 y 128 caracteres';
  }
  final hasUpper = RegExp(r'[A-Z]').hasMatch(value);
  final hasLower = RegExp(r'[a-z]').hasMatch(value);
  final hasDigit = RegExp(r'[0-9]').hasMatch(value);
  final hasSymbol = RegExp(r'[^A-Za-z0-9\s]').hasMatch(value);
  if (!hasUpper || !hasLower || !hasDigit || !hasSymbol) {
    return 'Incluye mayúscula, minúscula, número y un signo (ej. !@#\$%)';
  }
  return null;
}
