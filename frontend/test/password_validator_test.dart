import 'package:flutter_test/flutter_test.dart';
import 'package:forgialab_app/features/auth/presentation/utils/password_validator.dart';

void main() {
  group('validateStrongPassword', () {
    const expectedEmptyError = 'Ingresa una contraseña';
    const expectedLengthError =
        'La contraseña debe tener entre 8 y 128 caracteres';
    const expectedComplexityError =
        r'Incluye mayúscula, minúscula, número y un signo (ej. !@#$%)';

    test('rechaza null y vacío', () {
      expect(validateStrongPassword(null), expectedEmptyError);
      expect(validateStrongPassword(''), expectedEmptyError);
    });

    test('rechaza contraseñas menores a 8 caracteres', () {
      expect(validateStrongPassword('Aa1!xyz'), expectedLengthError);
    });

    test('rechaza contraseñas mayores a 128 caracteres', () {
      final tooLong = 'Aa1!${'x' * 125}';
      expect(tooLong.length, 129);
      expect(validateStrongPassword(tooLong), expectedLengthError);
    });

    test('rechaza contraseñas sin mayúscula', () {
      expect(validateStrongPassword('segura1!'), expectedComplexityError);
    });

    test('rechaza contraseñas sin minúscula', () {
      expect(validateStrongPassword('SEGURA1!'), expectedComplexityError);
    });

    test('rechaza contraseñas sin número', () {
      expect(validateStrongPassword('Segura!a'), expectedComplexityError);
    });

    test('rechaza contraseñas sin signo', () {
      expect(validateStrongPassword('Segura12'), expectedComplexityError);
    });

    test('no acepta espacio como falso signo', () {
      expect(validateStrongPassword('Password1 '), expectedComplexityError);
    });

    test('acepta contraseñas válidas', () {
      expect(validateStrongPassword('Segura1!'), isNull);
      expect(validateStrongPassword('Forgia#2026'), isNull);
    });

    test('cuenta la longitud en code points Unicode (emoji)', () {
      const sevenCodePointsWithEmoji = 'Aa1!😀aa';
      expect(sevenCodePointsWithEmoji.length, 8);
      expect(sevenCodePointsWithEmoji.runes.length, 7);
      expect(
        validateStrongPassword(sevenCodePointsWithEmoji),
        expectedLengthError,
      );

      final maxCodePointsWithEmoji = 'Aa1!${'😀' * 124}';
      expect(maxCodePointsWithEmoji.runes.length, 128);
      expect(validateStrongPassword(maxCodePointsWithEmoji), isNull);

      final overMaxCodePointsWithEmoji = 'Aa1!${'😀' * 125}';
      expect(overMaxCodePointsWithEmoji.runes.length, 129);
      expect(
        validateStrongPassword(overMaxCodePointsWithEmoji),
        expectedLengthError,
      );
    });

    test('passwordPolicyHint incluye los ejemplos literalmente', () {
      expect(
        passwordPolicyHint,
        r'Mínimo 8 caracteres, una mayúscula, una minúscula, un número y un signo (ej. !@#$%).',
      );
    });
  });
}
