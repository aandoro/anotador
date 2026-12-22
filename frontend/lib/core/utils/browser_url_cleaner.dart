import 'package:flutter/foundation.dart';

import 'browser_url_cleaner_stub.dart'
    if (dart.library.js_interop) 'browser_url_cleaner_web.dart' as impl;
import 'url_sanitizer.dart';

class BrowserUrlCleaner {
  BrowserUrlCleaner._();

  /// Permite interceptar llamadas a `replaceState` en tests unitarios/widgets.
  @visibleForTesting
  static void Function(String relativeUrl)? debugUrlReplacer;

  /// Limpia tokens y parámetros sensibles de la URL actual sin recargar.
  static void scrubCurrentUrl({
    Uri? currentUri,
    bool removeFlowParams = false,
    bool removeUnlinkParams = false,
  }) {
    final original = currentUri ?? Uri.base;
    final sanitized = sanitizeBrowserUri(
      original,
      removeFlowParams: removeFlowParams,
      removeUnlinkParams: removeUnlinkParams,
    );
    final originalRelative = toRelativeBrowserUrl(original);
    final sanitizedRelative = toRelativeBrowserUrl(sanitized);
    if (sanitizedRelative == originalRelative) return;

    final replacer = debugUrlReplacer ?? impl.replaceBrowserUrl;
    replacer(sanitizedRelative);
  }
}
