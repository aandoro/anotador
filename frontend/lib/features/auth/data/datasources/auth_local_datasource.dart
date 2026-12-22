import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../models/user_model.dart';

abstract class SecureTokenStore {
  Future<void> write({required String key, required String value});
  Future<String?> read({required String key});
  Future<void> delete({required String key});
}

class FlutterSecureTokenStore implements SecureTokenStore {
  final FlutterSecureStorage _storage;

  const FlutterSecureTokenStore([
    this._storage = const FlutterSecureStorage(),
  ]);

  @override
  Future<void> write({required String key, required String value}) {
    return _storage.write(key: key, value: value);
  }

  @override
  Future<String?> read({required String key}) {
    return _storage.read(key: key);
  }

  @override
  Future<void> delete({required String key}) {
    return _storage.delete(key: key);
  }
}

abstract class AuthLocalDataSource {
  Future<void> saveSession({
    required String token,
    String? refreshToken,
    required UserModel user,
  });
  Future<String?> getToken();
  Future<String?> getRefreshToken();
  Future<UserModel?> getCachedUser();
  Future<void> clearSession();
}

class AuthLocalDataSourceImpl implements AuthLocalDataSource {
  static const String _tokenKey = 'mio_auth_token';
  static const String _refreshTokenKey = 'mio_refresh_token';
  static const String _userKey = 'mio_user_data';

  final SecureTokenStore _secureStore;

  AuthLocalDataSourceImpl({SecureTokenStore? secureStore})
      : _secureStore = secureStore ?? const FlutterSecureTokenStore();

  @override
  Future<void> saveSession({
    required String token,
    String? refreshToken,
    required UserModel user,
  }) async {
    await _secureStore.write(key: _tokenKey, value: token);
    if (refreshToken != null && refreshToken.trim().isNotEmpty) {
      await _secureStore.write(
        key: _refreshTokenKey,
        value: refreshToken.trim(),
      );
    } else {
      await _safeDeleteSecure(_refreshTokenKey);
    }

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_userKey, json.encode(user.toJson()));
    await prefs.remove(_tokenKey);
    await prefs.remove(_refreshTokenKey);
  }

  @override
  Future<String?> getToken() => _readOrMigrateToken(_tokenKey);

  @override
  Future<String?> getRefreshToken() => _readOrMigrateToken(_refreshTokenKey);

  Future<String?> _readOrMigrateToken(String key) async {
    String? secureValue;
    try {
      secureValue = await _secureStore.read(key: key);
    } catch (_) {
      await _safeDeleteSecure(key);
      secureValue = null;
    }

    if (secureValue != null && secureValue.isNotEmpty) {
      return secureValue;
    }

    final prefs = await SharedPreferences.getInstance();
    final legacyValue = prefs.getString(key);
    if (legacyValue == null || legacyValue.trim().isEmpty) {
      return null;
    }

    final normalized = legacyValue.trim();
    try {
      await _secureStore.write(key: key, value: normalized);
      await prefs.remove(key);
    } catch (_) {
      // Si falla la escritura segura no se pierde el valor; se reintentará
      // en la próxima lectura.
    }
    return normalized;
  }

  Future<void> _safeDeleteSecure(String key) async {
    try {
      await _secureStore.delete(key: key);
    } catch (_) {
      // Ignora errores individuales de borrado en almacenamiento seguro.
    }
  }

  @override
  Future<UserModel?> getCachedUser() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_userKey);
    if (raw == null) return null;
    try {
      return UserModel.fromJson(json.decode(raw) as Map<String, dynamic>);
    } catch (_) {
      return null;
    }
  }

  @override
  Future<void> clearSession() async {
    await _safeDeleteSecure(_tokenKey);
    await _safeDeleteSecure(_refreshTokenKey);
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_tokenKey);
    await prefs.remove(_refreshTokenKey);
    await prefs.remove(_userKey);
  }
}