const Set<String> _alwaysSensitiveKeys = {
  'access_token',
  'refresh_token',
  'provider_token',
  'provider_refresh_token',
  'id_token',
  'token',
  'token_hash',
  'code',
  'expires_in',
  'expires_at',
  'token_type',
  'error',
  'error_code',
  'error_description',
};

const Set<String> _flowKeys = {
  'auth_flow',
  'relationship_flow',
  'relationship_token',
  'type',
};

/// Parsea un fragmento de URL con formato query (`key=value&...`) sin lanzar
/// [FormatException] ante fragmentos libres (por ejemplo `#seccion`).
Map<String, String> tryParseUrlFragment(String fragment) {
  if (fragment.isEmpty || !fragment.contains('=')) {
    return const <String, String>{};
  }
  try {
    return Uri.splitQueryString(fragment);
  } on FormatException {
    return const <String, String>{};
  } on ArgumentError {
    return const <String, String>{};
  }
}

/// Elimina tokens y parámetros sensibles de una URI de navegador.
///
/// Con [removeFlowParams] en `true` también limpia parámetros de flujo
/// (`auth_flow`, `relationship_flow`, `relationship_token`, `type`) y
/// normaliza el path `/reset-password` a `/`.
/// Con [removeUnlinkParams] en `true` elimina `relationship_token` y
/// `relationship_flow` (si vale `'unlink'`).
Uri sanitizeBrowserUri(
  Uri uri, {
  bool removeFlowParams = false,
  bool removeUnlinkParams = false,
}) {
  bool shouldDropKey(
    String key,
    String value, {
    required bool isFragment,
  }) {
    if (_alwaysSensitiveKeys.contains(key)) return true;
    if (isFragment && key == 'type') return true;
    if (removeFlowParams && _flowKeys.contains(key)) return true;
    if (removeUnlinkParams) {
      if (key == 'relationship_token') return true;
      if (key == 'relationship_flow' && value == 'unlink') return true;
    }
    return false;
  }

  final nextQuery = <String, List<String>>{};
  var queryChanged = false;
  for (final entry in uri.queryParametersAll.entries) {
    final keptValues = <String>[];
    for (final value in entry.value) {
      if (shouldDropKey(entry.key, value, isFragment: false)) {
        queryChanged = true;
      } else {
        keptValues.add(value);
      }
    }
    if (keptValues.isNotEmpty) {
      nextQuery[entry.key] = keptValues;
    }
  }

  String nextFragment = uri.fragment;
  if (uri.fragment.isNotEmpty) {
    final parsedFragment = tryParseUrlFragment(uri.fragment);
    if (parsedFragment.isNotEmpty) {
      final keptFragment = <String, String>{};
      var fragmentChanged = false;
      for (final entry in parsedFragment.entries) {
        if (shouldDropKey(entry.key, entry.value, isFragment: true)) {
          fragmentChanged = true;
        } else {
          keptFragment[entry.key] = entry.value;
        }
      }
      if (fragmentChanged) {
        nextFragment = keptFragment.isEmpty
            ? ''
            : Uri(queryParameters: keptFragment).query;
      }
    } else if (_alwaysSensitiveKeys
        .any((key) => uri.fragment.contains('$key='))) {
      // Fragmento malformado (p. ej. percent-encoding inválido) pero con
      // claves sensibles: se descarta entero para no filtrar tokens.
      nextFragment = '';
    }
  }

  var nextPath = uri.path;
  if (removeFlowParams && nextPath.endsWith('/reset-password')) {
    nextPath = '/';
  }

  final nextQueryString = queryChanged
      ? (nextQuery.isEmpty ? null : Uri(queryParameters: nextQuery).query)
      : (uri.hasQuery && uri.query.isNotEmpty ? uri.query : null);
  final nextFragmentString = nextFragment.isEmpty ? null : nextFragment;

  return Uri(
    scheme: uri.hasScheme ? uri.scheme : null,
    userInfo: uri.hasAuthority && uri.userInfo.isNotEmpty ? uri.userInfo : null,
    host: uri.hasAuthority ? uri.host : null,
    port: uri.hasPort ? uri.port : null,
    path: nextPath,
    query: nextQueryString,
    fragment: nextFragmentString,
  );
}

/// Convierte una URI en una URL relativa apta para `history.replaceState`.
String toRelativeBrowserUrl(Uri uri) {
  final path = uri.path.isEmpty ? '/' : uri.path;
  final buffer = StringBuffer(path);
  if (uri.hasQuery && uri.query.isNotEmpty) {
    buffer
      ..write('?')
      ..write(uri.query);
  }
  if (uri.hasFragment && uri.fragment.isNotEmpty) {
    buffer
      ..write('#')
      ..write(uri.fragment);
  }
  return buffer.toString();
}
