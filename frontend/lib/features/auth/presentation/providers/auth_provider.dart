import 'package:flutter/foundation.dart';
import '../../data/models/registration_result.dart';
import '../../data/models/user_model.dart';
import '../../data/repositories/auth_repository.dart';

enum AuthStatus { initial, authenticating, authenticated, unauthenticated }

class AuthProvider extends ChangeNotifier {
  final AuthRepository _repository;

  AuthStatus _status = AuthStatus.initial;
  UserModel? _currentUser;
  String? _errorMessage;
  bool _isActionLoading = false;

  /// Se invoca cuando la sesión se cierra o va a iniciarse otra, para que otros
  /// providers descarten datos del usuario anterior.
  final VoidCallback? onSessionCleared;

  AuthProvider({
    required AuthRepository repository,
    this.onSessionCleared,
  }) : _repository = repository;

  AuthStatus get status => _status;
  UserModel? get currentUser => _currentUser;
  String? get errorMessage => _errorMessage;
  bool get isActionLoading => _isActionLoading;
  bool get isAuthenticated => _status == AuthStatus.authenticated;

  Future<void> checkAuthStatus({Uri? authCallbackUri}) async {
    _status = AuthStatus.authenticating;
    _errorMessage = null;
    notifyListeners();

    try {
      _currentUser = authCallbackUri == null
          ? null
          : await _repository.completeEmailCallback(authCallbackUri);
      _currentUser ??= await _repository.restoreSession();
      if (_currentUser != null) {
        _status = AuthStatus.authenticated;
      } else {
        onSessionCleared?.call();
        _status = AuthStatus.unauthenticated;
      }
    } catch (e) {
      onSessionCleared?.call();
      _errorMessage = e.toString();
      _status = AuthStatus.unauthenticated;
    } finally {
      notifyListeners();
    }
  }

  Future<bool> login(String email, String password) async {
    onSessionCleared?.call();
    _isActionLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      _currentUser = await _repository.login(email.trim(), password);
      _status = AuthStatus.authenticated;
      _isActionLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString();
      _isActionLoading = false;
      notifyListeners();
      return false;
    }
  }

  Future<bool> signInWithGoogle() async {
    _isActionLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      await _repository.signInWithGoogle();
      _isActionLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString().replaceAll('Exception: ', '');
      _isActionLoading = false;
      notifyListeners();
      return false;
    }
  }

  Future<RegistrationResult?> register({
    required String email,
    required String password,
    required String firstName,
    required String lastName,
  }) async {
    onSessionCleared?.call();
    _isActionLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final result = await _repository.register(
        email: email.trim(),
        password: password,
        firstName: firstName.trim(),
        lastName: lastName.trim(),
      );
      if (result.status == RegistrationStatus.authenticated &&
          result.user != null) {
        _currentUser = result.user;
        _status = AuthStatus.authenticated;
      } else {
        _currentUser = null;
        _status = AuthStatus.unauthenticated;
      }
      _isActionLoading = false;
      notifyListeners();
      return result;
    } catch (e) {
      _errorMessage = e.toString().replaceAll('Exception: ', '');
      _isActionLoading = false;
      notifyListeners();
      return null;
    }
  }

  Future<bool> updateProfile({
    required String firstName,
    required String lastName,
  }) async {
    _isActionLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      _currentUser = await _repository.updateProfile(
        firstName: firstName.trim(),
        lastName: lastName.trim(),
      );
      _isActionLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString();
      _isActionLoading = false;
      notifyListeners();
      return false;
    }
  }

  Future<bool> uploadAvatarBytes({
    required List<int> bytes,
    required String filename,
  }) async {
    _isActionLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      _currentUser = await _repository.uploadAvatarBytes(
        bytes: bytes,
        filename: filename,
      );
      _isActionLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString();
      _isActionLoading = false;
      notifyListeners();
      return false;
    }
  }

  void handleSessionExpired() {
    onSessionCleared?.call();
    if (_status == AuthStatus.authenticated || _currentUser != null) {
      _currentUser = null;
      _status = AuthStatus.unauthenticated;
      notifyListeners();
    }
  }

  Future<void> logout() async {
    await _repository.logout();
    onSessionCleared?.call();
    _currentUser = null;
    _status = AuthStatus.unauthenticated;
    notifyListeners();
  }

  Future<bool> forgotPassword(String email) async {
    _isActionLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      await _repository.forgotPassword(email.trim());
      _isActionLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString().replaceAll('Exception: ', '');
      _isActionLoading = false;
      notifyListeners();
      return false;
    }
  }

  Future<bool> resetPassword(String token, String newPassword) async {
    _isActionLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      await _repository.resetPassword(
        token: token.trim(),
        newPassword: newPassword,
      );
      _isActionLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString().replaceAll('Exception: ', '');
      _isActionLoading = false;
      notifyListeners();
      return false;
    }
  }

  Future<bool> updatePassword(String newPassword) async {
    _isActionLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      await _repository.updatePassword(newPassword);
      _isActionLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString().replaceAll('Exception: ', '');
      _isActionLoading = false;
      notifyListeners();
      return false;
    }
  }
}