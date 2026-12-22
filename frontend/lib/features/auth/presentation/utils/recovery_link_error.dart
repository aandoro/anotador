import '../../../../core/utils/url_sanitizer.dart';

String? recoveryLinkErrorMessage(Uri uri) {
  final fragment = tryParseUrlFragment(uri.fragment);
  final errorCode =
      uri.queryParameters['error_code'] ?? fragment['error_code'];

  if (errorCode == null) return null;
  if (errorCode == 'otp_expired') {
    return 'Este enlace de recuperación venció o ya no es válido. Solicita uno nuevo.';
  }
  return 'No se pudo validar el enlace de recuperación. Solicita uno nuevo.';
}
