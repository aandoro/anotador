import 'package:supabase_flutter/supabase_flutter.dart';

import '../../../../core/network/api_client.dart';
import '../../../../core/utils/url_sanitizer.dart';
import '../datasources/auth_local_datasource.dart';
import '../datasources/auth_remote_datasource.dart';
import '../models/registration_result.dart';
import '../models/user_model.dart';

class AuthRepository {
  final AuthRemoteDataSource remoteDataSource;
  final AuthLocalDataSource localDataSource;
  final ApiClient apiClient;
  final SupabaseClient? supabaseClient;

  /// Se invoca cuando un intento de renovar la sesión falla de forma definitiva
  /// (token revocado o vencido) para limpiar el estado global y volver al login.
  void Function()? onSessionExpired;

  AuthRepository({
    required this.remoteDataSource,
    required this.localDataSource,
    required this.apiClient,
    this.supabaseClient,
    this.onSessionExpired,
  }) {
    apiClient.onUnauthorized = refreshAccessToken;
  }

  /// Renueva el access token cuando el backend responde 401 (token vencido).
  /// Devuelve el nuevo token o `null` si no fue posible renovarlo.
  Future<String?> refreshAccessToken() async {
    final client = supabaseClient;
    if (client != null && client.auth.currentSession != null) {
      try {
        final response = await client.auth.refreshSession();
        final session = response.session ?? client.auth.currentSession;
        final token = session?.accessToken;
        if (token == null || token.isEmpty) return null;
        apiClient.setAuthToken(token);
        final cachedUser = await localDataSource.getCachedUser();
        if (cachedUser != null) {
          await localDataSource.saveSession(
            token: token,
            refreshToken: session?.refreshToken,
            user: cachedUser,
          );
        }
        return token;
      } on AuthException {
        await logout();
        onSessionExpired?.call();
        return null;
      } catch (_) {
        return null;
      }
    }

    final refreshToken = await localDataSource.getRefreshToken();
    if (refreshToken == null || refreshToken.isEmpty) return null;

    try {
      final data = await remoteDataSource.refreshToken(refreshToken);
      final newToken = data['access_token'] as String?;
      if (newToken == null || newToken.isEmpty) return null;
      final newRefresh = (data['refresh_token'] as String?) ?? refreshToken;
      final userJson = data['user'];
      final user = userJson is Map<String, dynamic>
          ? UserModel.fromJson(userJson)
          : await localDataSource.getCachedUser();
      apiClient.setAuthToken(newToken);
      if (user != null) {
        await localDataSource.saveSession(
          token: newToken,
          refreshToken: newRefresh,
          user: user,
        );
      }
      return newToken;
    } on ApiException catch (e) {
      final status = e.statusCode;
      if (status == 400 || status == 401 || status == 403) {
        await logout();
        onSessionExpired?.call();
      }
      return null;
    } catch (_) {
      // Errores transitorios de red o 5xx no deben cerrar la sesión.
      return null;
    }
  }

  Future<void> signInWithGoogle() async {
    final client = supabaseClient;
    if (client == null) {
      throw StateError(
        'Google Sign-In no está configurado. Define SUPABASE_URL y SUPABASE_ANON_KEY.',
      );
    }

    final started = await client.auth.signInWithOAuth(
      OAuthProvider.google,
      redirectTo: Uri.base.origin,
    );
    if (!started) {
      throw Exception('No se pudo iniciar el acceso con Google.');
    }
  }

  Future<UserModel> login(String email, String password) async {
    final data = await remoteDataSource.login(email, password);
    final token = data['access_token'] as String?;
    if (token == null || token.isEmpty) {
      throw Exception(
        data['message'] as String? ??
            'Cuenta creada. Verifica tu correo y luego inicia sesión.',
      );
    }
    final refreshToken = data['refresh_token'] as String?;
    final user = UserModel.fromJson(data['user'] as Map<String, dynamic>);
    apiClient.setAuthToken(token);
    await localDataSource.saveSession(
      token: token,
      refreshToken: refreshToken,
      user: user,
    );
    return user;
  }

  Future<RegistrationResult> register({
    required String email,
    required String password,
    required String firstName,
    required String lastName,
  }) async {
    final data = await remoteDataSource.register(
      email: email,
      password: password,
      firstName: firstName,
      lastName: lastName,
    );
    final token = data['access_token'] as String?;
    final rawUser = data['user'];
    final user =
        rawUser is Map<String, dynamic> ? UserModel.fromJson(rawUser) : null;
    if (token == null || token.isEmpty || user == null) {
      return RegistrationResult(
        status: RegistrationStatus.emailConfirmationRequired,
        user: user,
        message: data['message'] as String? ??
            'Si el correo no estaba registrado, enviamos un enlace de confirmación a tu casilla. Si ya tenías una cuenta, iniciá sesión o recuperá tu contraseña.',
      );
    }
    final refreshToken = data['refresh_token'] as String?;
    apiClient.setAuthToken(token);
    await localDataSource.saveSession(
      token: token,
      refreshToken: refreshToken,
      user: user,
    );
    return RegistrationResult(
      status: RegistrationStatus.authenticated,
      user: user,
    );
  }

  Future<UserModel?> completeEmailCallback(Uri uri) async {
    if (supabaseClient?.auth.currentSession != null) {
      return restoreSession();
    }

    final fragment = tryParseUrlFragment(uri.fragment);
    final accessToken =
        fragment['access_token'] ?? uri.queryParameters['access_token'];
    if (accessToken == null || accessToken.isEmpty) return null;

    final refreshToken =
        fragment['refresh_token'] ?? uri.queryParameters['refresh_token'];
    apiClient.setAuthToken(accessToken);
    try {
      final user = await remoteDataSource.getProfile();
      await localDataSource.saveSession(
        token: accessToken,
        refreshToken: refreshToken,
        user: user,
      );
      return user;
    } catch (_) {
      await logout();
      rethrow;
    }
  }

  Future<UserModel?> restoreSession() async {
    final supabaseSession = supabaseClient?.auth.currentSession;
    if (supabaseSession != null) {
      apiClient.setAuthToken(supabaseSession.accessToken);
      try {
        final user = await remoteDataSource.getProfile();
        final activeSession =
            supabaseClient?.auth.currentSession ?? supabaseSession;
        await localDataSource.saveSession(
          token: activeSession.accessToken,
          refreshToken: activeSession.refreshToken,
          user: user,
        );
        return user;
      } catch (_) {
        apiClient.setAuthToken(null);
        rethrow;
      }
    }

    final token = await localDataSource.getToken();
    final refreshToken = await localDataSource.getRefreshToken();

    if (token == null || token.isEmpty) {
      if (refreshToken != null && refreshToken.isNotEmpty) {
        return await _attemptRefresh(refreshToken);
      }
      return null;
    }

    apiClient.setAuthToken(token);
    try {
      final user = await remoteDataSource.getProfile();
      final activeToken = (await localDataSource.getToken()) ?? token;
      final activeRefreshToken =
          (await localDataSource.getRefreshToken()) ?? refreshToken;
      await localDataSource.saveSession(
        token: activeToken,
        refreshToken: activeRefreshToken,
        user: user,
      );
      return user;
    } on ApiException catch (e) {
      if (e.statusCode == 401) {
        // ApiClient._send ya intentó renovar mediante refreshAccessToken().
        // Solo limpiamos si quedaba un access token sin refresh token.
        final remainingToken = await localDataSource.getToken();
        final remainingRefresh = await localDataSource.getRefreshToken();
        if (remainingToken != null &&
            (remainingRefresh == null || remainingRefresh.isEmpty)) {
          await logout();
        }
        return null;
      }
      final latestRefreshToken = await localDataSource.getRefreshToken();
      if (latestRefreshToken != null && latestRefreshToken.isNotEmpty) {
        return await _attemptRefresh(latestRefreshToken);
      }
      await logout();
      return null;
    } catch (_) {
      final latestRefreshToken = await localDataSource.getRefreshToken();
      if (latestRefreshToken != null && latestRefreshToken.isNotEmpty) {
        return await _attemptRefresh(latestRefreshToken);
      }
      await logout();
      return null;
    }
  }

  Future<UserModel?> _attemptRefresh(String refreshToken) async {
    try {
      final data = await remoteDataSource.refreshToken(refreshToken);
      final newToken = data['access_token'] as String;
      final newRefreshToken = (data['refresh_token'] as String?) ?? refreshToken;
      final user = UserModel.fromJson(data['user'] as Map<String, dynamic>);

      apiClient.setAuthToken(newToken);
      await localDataSource.saveSession(
        token: newToken,
        refreshToken: newRefreshToken,
        user: user,
      );
      return user;
    } on NetworkException {
      // Errores transitorios de red no deben cerrar la sesión.
      return null;
    } on ApiException catch (e) {
      final status = e.statusCode;
      if (status == 400 || status == 401 || status == 403) {
        await logout();
        onSessionExpired?.call();
      }
      return null;
    } catch (_) {
      await logout();
      return null;
    }
  }

  Future<UserModel> updateProfile({
    required String firstName,
    required String lastName,
  }) async {
    final updatedUser = await remoteDataSource.updateProfile(
      firstName: firstName,
      lastName: lastName,
    );
    final token = await localDataSource.getToken();
    final refreshToken = await localDataSource.getRefreshToken();
    if (token != null) {
      await localDataSource.saveSession(
        token: token,
        refreshToken: refreshToken,
        user: updatedUser,
      );
    }
    return updatedUser;
  }

  Future<UserModel> uploadAvatarBytes({
    required List<int> bytes,
    required String filename,
  }) async {
    final updatedUser = await remoteDataSource.uploadAvatarBytes(
      bytes: bytes,
      filename: filename,
    );
    final token = await localDataSource.getToken();
    final refreshToken = await localDataSource.getRefreshToken();
    if (token != null) {
      await localDataSource.saveSession(
        token: token,
        refreshToken: refreshToken,
        user: updatedUser,
      );
    }
    return updatedUser;
  }

  Future<void> logout() async {
    try {
      if (supabaseClient?.auth.currentSession != null) {
        await supabaseClient!.auth.signOut();
      }
    } finally {
      await localDataSource.clearSession();
      apiClient.setAuthToken(null);
    }
  }

  Future<String> forgotPassword(String email) async {
    return await remoteDataSource.forgotPassword(email);
  }

  Future<String> resetPassword({
    required String token,
    required String newPassword,
  }) async {
    return await remoteDataSource.resetPassword(
      token: token,
      newPassword: newPassword,
    );
  }

  Future<String> updatePassword(String newPassword) {
    return remoteDataSource.updatePassword(newPassword);
  }
}