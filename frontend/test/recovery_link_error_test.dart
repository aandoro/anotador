import 'package:flutter_test/flutter_test.dart';
import 'package:forgialab_app/features/auth/presentation/utils/recovery_link_error.dart';

void main() {
  group('recoveryLinkErrorMessage', () {
    test('explains expired recovery links', () {
      final uri = Uri.parse(
        'https://anotador-swart.vercel.app/reset-password'
        '?error=access_denied&error_code=otp_expired'
        '&error_description=Email+link+is+invalid+or+has+expired',
      );

      expect(
        recoveryLinkErrorMessage(uri),
        'Este enlace de recuperación venció o ya no es válido. Solicita uno nuevo.',
      );
    });

    test('handles other Supabase recovery errors', () {
      final uri = Uri.parse(
        'https://anotador-swart.vercel.app/reset-password?error_code=access_denied',
      );

      expect(
        recoveryLinkErrorMessage(uri),
        'No se pudo validar el enlace de recuperación. Solicita uno nuevo.',
      );
    });

    test('returns null when the callback has no error', () {
      final uri = Uri.parse(
        'https://anotador-swart.vercel.app/reset-password#type=recovery',
      );

      expect(recoveryLinkErrorMessage(uri), isNull);
    });
  });
}
