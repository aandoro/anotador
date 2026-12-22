import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, {this.statusCode});

  @override
  String toString() => message;
}

class NetworkException implements Exception {
  final String message;

  NetworkException(this.message);

  @override
  String toString() => message;
}

class ApiClient {
  final http.Client _client;
  final Duration _timeout;
  String? _authToken;
  Future<String?>? _refreshFuture;

  /// Callback para renovar el token ante un 401. Devuelve el nuevo token o
  /// `null` si no se pudo renovar. Lo configura el repositorio de auth.
  Future<String?> Function()? onUnauthorized;

  ApiClient({
    http.Client? client,
    Duration timeout = const Duration(seconds: 15),
  })  : _client = client ?? http.Client(),
        _timeout = timeout;

  void setAuthToken(String? token) {
    _authToken = token;
  }

  bool _isPublicAuthEndpoint(Uri uri) {
    final path = uri.path.replaceAll(RegExp(r'/+$'), '');
    return path.endsWith('/auth/login') ||
        path.endsWith('/auth/register') ||
        path.endsWith('/auth/refresh') ||
        path.endsWith('/auth/forgot-password') ||
        path.endsWith('/auth/reset-password');
  }

  Future<String?> _runRefresh(Future<String?> Function() handler) async {
    try {
      return await handler();
    } catch (_) {
      return null;
    } finally {
      _refreshFuture = null;
    }
  }

  /// Ejecuta la petición y, si responde 401 con un token activo, intenta
  /// renovarlo una sola vez (single-flight) y reintenta la petición.
  Future<http.Response> _send(
    Uri uri,
    Future<http.Response> Function() request,
  ) async {
    final tokenAtStart = _authToken;
    final response = await request();
    final handler = onUnauthorized;
    if (_isPublicAuthEndpoint(uri) ||
        response.statusCode != 401 ||
        handler == null ||
        tokenAtStart == null ||
        tokenAtStart.isEmpty) {
      return response;
    }

    if (_authToken != null &&
        _authToken!.isNotEmpty &&
        _authToken != tokenAtStart) {
      return request();
    }

    final newToken = await (_refreshFuture ??= _runRefresh(handler));
    if (newToken == null || newToken.isEmpty) return response;
    _authToken = newToken;
    return request();
  }

  Map<String, String> _buildHeaders(Map<String, String>? extra, {Uri? uri}) {
    final headers = <String, String>{
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    };
    final includeAuth = uri == null || !_isPublicAuthEndpoint(uri);
    if (includeAuth && _authToken != null && _authToken!.isNotEmpty) {
      headers['Authorization'] = 'Bearer $_authToken';
    }
    if (extra != null) {
      headers.addAll(extra);
    }
    return headers;
  }

  Future<dynamic> get(String url, {Map<String, String>? headers}) async {
    try {
      final uri = Uri.parse(url);
      final response = await _send(
        uri,
        () => _client
            .get(uri, headers: _buildHeaders(headers, uri: uri))
            .timeout(_timeout),
      );
      return _processResponse(response);
    } on TimeoutException {
      throw NetworkException(
          'Tiempo de espera agotado al conectar al servidor.');
    } on http.ClientException catch (e) {
      throw NetworkException('Error de red: ${e.message}');
    } catch (e) {
      if (e is ApiException || e is NetworkException) rethrow;
      throw NetworkException('Error de comunicación: $e');
    }
  }

  Future<List<int>> getBytes(String url, {Map<String, String>? headers}) async {
    final response = await getFile(url, headers: headers);
    return response.bodyBytes;
  }

  Future<http.Response> getFile(String url,
      {Map<String, String>? headers}) async {
    try {
      final uri = Uri.parse(url);
      final response = await _send(
        uri,
        () => _client
            .get(
              uri,
              headers: _buildHeaders(headers, uri: uri),
            )
            .timeout(_timeout),
      );
      if (response.statusCode >= 200 && response.statusCode < 300) {
        return response;
      }
      _processResponse(response);
      throw ApiException('Error descargando el archivo',
          statusCode: response.statusCode);
    } on TimeoutException {
      throw NetworkException(
          'Tiempo de espera agotado al descargar el archivo.');
    } on http.ClientException catch (e) {
      throw NetworkException('Error de red: ${e.message}');
    }
  }

  Future<dynamic> post(
    String url, {
    Map<String, dynamic>? body,
    Map<String, String>? headers,
  }) async {
    try {
      final uri = Uri.parse(url);
      final response = await _send(
        uri,
        () => _client
            .post(
              uri,
              headers: _buildHeaders(headers, uri: uri),
              body: body != null ? json.encode(body) : null,
            )
            .timeout(_timeout),
      );
      return _processResponse(response);
    } on TimeoutException {
      throw NetworkException(
          'Tiempo de espera agotado al conectar al servidor.');
    } on http.ClientException catch (e) {
      throw NetworkException('Error de red: ${e.message}');
    } catch (e) {
      if (e is ApiException || e is NetworkException) rethrow;
      throw NetworkException('Error de comunicación: $e');
    }
  }

  Future<dynamic> put(
    String url, {
    Map<String, dynamic>? body,
    Map<String, String>? headers,
  }) async {
    try {
      final uri = Uri.parse(url);
      final response = await _send(
        uri,
        () => _client
            .put(
              uri,
              headers: _buildHeaders(headers, uri: uri),
              body: body != null ? json.encode(body) : null,
            )
            .timeout(_timeout),
      );
      return _processResponse(response);
    } on TimeoutException {
      throw NetworkException(
          'Tiempo de espera agotado al conectar al servidor.');
    } on http.ClientException catch (e) {
      throw NetworkException('Error de red: ${e.message}');
    } catch (e) {
      if (e is ApiException || e is NetworkException) rethrow;
      throw NetworkException('Error de comunicación: $e');
    }
  }

  Future<dynamic> delete(
    String url, {
    Map<String, String>? headers,
  }) async {
    try {
      final uri = Uri.parse(url);
      final response = await _send(
        uri,
        () => _client
            .delete(uri, headers: _buildHeaders(headers, uri: uri))
            .timeout(_timeout),
      );
      return _processResponse(response);
    } on TimeoutException {
      throw NetworkException(
          'Tiempo de espera agotado al conectar al servidor.');
    } on http.ClientException catch (e) {
      throw NetworkException('Error de red: ${e.message}');
    } catch (e) {
      if (e is ApiException || e is NetworkException) rethrow;
      throw NetworkException('Error de comunicación: $e');
    }
  }

  Future<dynamic> postMultipartBytes({
    required String url,
    required List<int> bytes,
    required String filename,
    String fieldName = 'file',
    Map<String, String>? headers,
  }) async {
    try {
      final uri = Uri.parse(url);
      Future<http.Response> sendOnce() async {
        final request = http.MultipartRequest('POST', uri);
        if (!_isPublicAuthEndpoint(uri) &&
            _authToken != null &&
            _authToken!.isNotEmpty) {
          request.headers['Authorization'] = 'Bearer $_authToken';
        }
        if (headers != null) {
          request.headers.addAll(headers);
        }
        final ext = filename.split('.').last.toLowerCase();
        MediaType? mediaType;
        if (ext == 'jpg' || ext == 'jpeg') {
          mediaType = MediaType('image', 'jpeg');
        } else if (ext == 'png') {
          mediaType = MediaType('image', 'png');
        } else if (ext == 'webp') {
          mediaType = MediaType('image', 'webp');
        } else if (ext == 'xlsx') {
          mediaType = MediaType(
            'application',
            'vnd.openxmlformats-officedocument.spreadsheetml.sheet',
          );
        }
        request.files.add(http.MultipartFile.fromBytes(
          fieldName,
          bytes,
          filename: filename,
          contentType: mediaType,
        ));
        final streamed = await request.send().timeout(_timeout);
        return http.Response.fromStream(streamed);
      }

      final response = await _send(uri, sendOnce);
      return _processResponse(response);
    } on TimeoutException {
      throw NetworkException('Tiempo de espera agotado al subir el archivo.');
    } on http.ClientException catch (e) {
      throw NetworkException('Error de red al subir archivo: ${e.message}');
    } catch (e) {
      if (e is ApiException || e is NetworkException) rethrow;
      throw NetworkException('Error subiendo archivo: $e');
    }
  }

  dynamic _processResponse(http.Response response) {
    dynamic body;
    try {
      body = json.decode(utf8.decode(response.bodyBytes));
    } catch (_) {
      body = null;
    }

    if (response.statusCode >= 200 && response.statusCode < 300) {
      return body;
    } else {
      String message = 'Error en la petición (${response.statusCode})';
      if (body is Map<String, dynamic>) {
        if (body['detail'] != null) {
          final detail = body['detail'];
          if (detail is List<dynamic>) {
            message = detail.map((item) {
              if (item is Map<String, dynamic>) {
                final row = item['row'] == null ? '' : 'Fila ${item['row']} · ';
                final field = item['field'] == null ? '' : '${item['field']}: ';
                return '$row$field${item['message'] ?? item['msg'] ?? item}';
              }
              return item.toString();
            }).join('\n');
          } else {
            message = detail.toString();
          }
        } else if (body['message'] != null) {
          message = body['message'].toString();
        }
      }
      throw ApiException(message, statusCode: response.statusCode);
    }
  }

  void close() {
    _client.close();
  }
}
