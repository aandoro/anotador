import 'dart:js_interop';

@JS('window.history.replaceState')
external void _historyReplaceState(JSAny? data, String unused, String url);

void replaceBrowserUrl(String relativeUrl) {
  try {
    _historyReplaceState(null, '', relativeUrl);
  } catch (_) {
    // Evita fallos en navegadores o contextos restringidos sin History API.
  }
}
