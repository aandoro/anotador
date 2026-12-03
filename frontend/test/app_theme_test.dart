import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:forgialab_app/core/constants/app_colors.dart';
import 'package:forgialab_app/core/theme/app_theme.dart';

void main() {
  test('ForgiaLab theme uses the brand palette and Space Grotesk', () {
    final theme = AppTheme.darkTheme;

    expect(theme.colorScheme.primary, const Color(0xFFE6B87D));
    expect(theme.colorScheme.onPrimary, const Color(0xFF182B26));
    expect(theme.colorScheme.secondary, const Color(0xFF6EE7B7));
    expect(theme.colorScheme.error, const Color(0xFFF87171));
    expect(theme.colorScheme.background, const Color(0xFF182B26));
    expect(theme.colorScheme.onBackground, const Color(0xFFF4F5F0));
    expect(theme.scaffoldBackgroundColor, const Color(0xFF182B26));
    expect(theme.cardColor, const Color(0xFF223A34));
    expect(theme.colorScheme.onSurface, const Color(0xFFF4F5F0));
    expect(theme.colorScheme.onSurfaceVariant, const Color(0xFF9FB3AD));
    expect(theme.colorScheme.outline, const Color(0xFF2F4D45));
    expect(
      theme.inputDecorationTheme.enabledBorder?.borderSide.color,
      const Color(0xFF2F4D45),
    );
    expect(
      theme.inputDecorationTheme.focusedBorder?.borderSide.color,
      const Color(0xFFE6B87D),
    );
    expect(
      theme.textTheme.bodyMedium?.fontFamily,
      GoogleFonts.spaceGrotesk().fontFamily,
    );
    expect(AppColors.success, theme.colorScheme.secondary);
  });
}
