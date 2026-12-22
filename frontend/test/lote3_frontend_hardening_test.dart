import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:forgialab_app/core/constants/api_endpoints.dart';
import 'package:forgialab_app/core/layout/app_shell.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/core/utils/browser_url_cleaner.dart';
import 'package:forgialab_app/core/utils/url_sanitizer.dart';
import 'package:forgialab_app/features/auth/data/datasources/auth_local_datasource.dart';
import 'package:forgialab_app/features/auth/data/datasources/auth_remote_datasource.dart';
import 'package:forgialab_app/features/auth/data/models/registration_result.dart';
import 'package:forgialab_app/features/auth/data/models/user_model.dart';
import 'package:forgialab_app/features/auth/data/repositories/auth_repository.dart';
import 'package:forgialab_app/features/auth/presentation/providers/auth_provider.dart';
import 'package:forgialab_app/features/auth/presentation/screens/reset_password_screen.dart';
import 'package:forgialab_app/features/auth/presentation/utils/recovery_link_error.dart';
import 'package:forgialab_app/features/dashboard/data/datasources/sponsor_remote_data_source.dart';
import 'package:forgialab_app/features/dashboard/domain/entities/sponsor.dart';
import 'package:forgialab_app/features/dashboard/presentation/screens/dashboard_screen.dart';
import 'package:forgialab_app/features/records/data/datasources/exercise_remote_datasource.dart';
import 'package:forgialab_app/features/records/data/datasources/personal_record_remote_datasource.dart';
import 'package:forgialab_app/features/records/domain/entities/exercise.dart';
import 'package:forgialab_app/features/records/domain/entities/personal_record.dart';
import 'package:forgialab_app/features/records/domain/entities/progression_group.dart';
import 'package:forgialab_app/features/records/presentation/providers/records_provider.dart';
import 'package:forgialab_app/main.dart';

class _InMemorySecureStore implements SecureTokenStore {
  final Map<String, String> values = {};
  bool failRead = false;
  bool failWrite = false;
  bool failDelete = false;

  @override
  Future<void> write({required String key, required String value}) async {
    if (failWrite) throw Exception('secure write failed');
    values[key] = value;
  }

  @override
  Future<String?> read({required String key}) async {
    if (failRead) throw Exception('secure read failed');
    return values[key];
  }

  @override
  Future<void> delete({required String key}) async {
    if (failDelete) throw Exception('secure delete failed');
    values.remove(key);
  }
}

class _InMemoryLocalDataSource implements AuthLocalDataSource {
  String? token;
  String? refreshToken;
  UserModel? user;
  bool cleared = false;

  @override
  Future<void> saveSession({
    required String token,
    String? refreshToken,
    required UserModel user,
  }) async {
    this.token = token;
    this.refreshToken = refreshToken;
    this.user = user;
    cleared = false;
  }

  @override
  Future<String?> getToken() async => token;

  @override
  Future<String?> getRefreshToken() async => refreshToken;

  @override
  Future<UserModel?> getCachedUser() async => user;

  @override
  Future<void> clearSession() async {
    token = null;
    refreshToken = null;
    user = null;
    cleared = true;
  }
}

class _StubAuthRemote implements AuthRemoteDataSource {
  UserModel user = const UserModel(
    id: 'u1',
    email: 'a@b.com',
    firstName: 'Ana',
    lastName: 'Lopez',
    role: 'athlete',
  );

  @override
  Future<Map<String, dynamic>> login(String email, String password) async => {
        'access_token': 'tok-login',
        'refresh_token': 'ref-login',
        'user': user.toJson(),
      };

  @override
  Future<Map<String, dynamic>> register({
    required String email,
    required String password,
    required String firstName,
    required String lastName,
  }) async =>
      {
        'access_token': 'tok-reg',
        'refresh_token': 'ref-reg',
        'user': user.toJson(),
      };

  @override
  Future<Map<String, dynamic>> refreshToken(String refreshToken) async => {};

  @override
  Future<UserModel> getProfile() async => user;

  @override
  Future<UserModel> updateProfile({
    required String firstName,
    required String lastName,
  }) async =>
      user;

  @override
  Future<UserModel> uploadAvatarBytes({
    required List<int> bytes,
    required String filename,
  }) async =>
      user;

  @override
  Future<String> forgotPassword(String email) async => 'ok';

  @override
  Future<String> resetPassword({
    required String token,
    required String newPassword,
  }) async =>
      'ok';

  @override
  Future<String> updatePassword(String newPassword) async => 'ok';
}

class _CompleterExerciseDataSource implements ExerciseRemoteDataSource {
  Completer<List<Exercise>>? completer;

  @override
  Future<List<Exercise>> searchExercises(String query) =>
      completer?.future ?? Future.value([]);
}

class _CompleterRecordDataSource implements PersonalRecordRemoteDataSource {
  Completer<List<PersonalRecord>>? recordsCompleter;
  Completer<List<ProgressionGroup>>? progressionCompleter;
  Completer<PersonalRecord>? createCompleter;

  @override
  Future<List<PersonalRecord>> fetchUserRecords() => recordsCompleter!.future;

  @override
  Future<List<ProgressionGroup>> fetchProgressionSummary() =>
      progressionCompleter!.future;

  @override
  Future<PersonalRecord> createRecord(PersonalRecord record) =>
      createCompleter?.future ?? Future.value(record);

  @override
  Future<PersonalRecord> updateRecord(PersonalRecord record) async => record;

  @override
  Future<void> deleteRecord(String recordId) async {}
}

class _FakeSponsorDataSource implements SponsorRemoteDataSource {
  @override
  Future<Sponsor?> fetchActiveSponsor() async => null;

  @override
  Future<void> registerClick(String sponsorId) async {}
}

class _RecordingApiClient extends ApiClient {
  final List<String> getUrls = [];
  final List<String> postUrls = [];
  void Function(String url)? onPost;

  @override
  Future<dynamic> get(String url, {Map<String, String>? headers}) async {
    getUrls.add(url);
    return [];
  }

  @override
  Future<dynamic> post(
    String url, {
    Map<String, dynamic>? body,
    Map<String, String>? headers,
  }) async {
    onPost?.call(url);
    postUrls.add(url);
    return {'status': 'ok'};
  }
}

class _FakeAuthRepository extends AuthRepository {
  UserModel? callbackUser;
  UserModel? sessionUser;

  _FakeAuthRepository({
    required super.remoteDataSource,
    required super.localDataSource,
    required super.apiClient,
  });

  @override
  Future<UserModel?> completeEmailCallback(Uri uri) async => callbackUser;

  @override
  Future<UserModel?> restoreSession() async => sessionUser;

  @override
  Future<UserModel> login(String email, String password) async {
    return sessionUser ??
        const UserModel(
          id: 'u1',
          email: 'a@b.com',
          firstName: 'Ana',
          lastName: 'Lopez',
          role: 'athlete',
        );
  }

  @override
  Future<RegistrationResult> register({
    required String email,
    required String password,
    required String firstName,
    required String lastName,
  }) async {
    return const RegistrationResult(
      status: RegistrationStatus.emailConfirmationRequired,
      message: 'Verifica tu correo',
    );
  }

  @override
  Future<void> logout() async {}
}

http.Response _jsonResponse(Object body, int status) {
  return http.Response(
    json.encode(body),
    status,
    headers: {'content-type': 'application/json'},
  );
}

void main() {
  const sampleUser = UserModel(
    id: 'user-1',
    email: 'atleta@forgia.app',
    firstName: 'Ana',
    lastName: 'Lopez',
    role: 'athlete',
  );

  tearDown(() {
    BrowserUrlCleaner.debugUrlReplacer = null;
  });

  group('1. ApiClient interceptor 401 single-flight y AuthRepository', () {
    test('reintenta una petición con 401 usando el nuevo Bearer token',
        () async {
      final seenAuthHeaders = <String?>[];
      final client = MockClient((request) async {
        seenAuthHeaders.add(request.headers['Authorization']);
        if (request.headers['Authorization'] == 'Bearer expired-token') {
          return _jsonResponse({'detail': 'Token expirado'}, 401);
        }
        return _jsonResponse({'ok': true}, 200);
      });

      final apiClient = ApiClient(client: client);
      apiClient.setAuthToken('expired-token');
      var refreshCalls = 0;
      apiClient.onUnauthorized = () async {
        refreshCalls++;
        return 'fresh-token';
      };

      final result = await apiClient.get(ApiEndpoints.me);
      expect(result, {'ok': true});
      expect(refreshCalls, 1);
      expect(seenAuthHeaders, ['Bearer expired-token', 'Bearer fresh-token']);
    });

    test('3 peticiones concurrentes con 401 disparan onUnauthorized 1 sola vez',
        () async {
      final refreshCompleter = Completer<String?>();
      var refreshCalls = 0;
      final client = MockClient((request) async {
        if (request.headers['Authorization'] == 'Bearer stale') {
          return _jsonResponse({'detail': 'expired'}, 401);
        }
        return _jsonResponse({'path': request.url.path}, 200);
      });

      final apiClient = ApiClient(client: client);
      apiClient.setAuthToken('stale');
      apiClient.onUnauthorized = () {
        refreshCalls++;
        return refreshCompleter.future;
      };

      final futures = [
        apiClient.get(ApiEndpoints.me),
        apiClient.get(ApiEndpoints.records),
        apiClient.get(ApiEndpoints.exercises),
      ];

      await Future<void>.delayed(const Duration(milliseconds: 10));
      expect(refreshCalls, 1);
      refreshCompleter.complete('rotated-token');

      final results = await Future.wait(futures);
      expect(results.length, 3);
      expect(refreshCalls, 1);
    });

    test(
        'los 5 endpoints públicos de auth no envían Authorization ni disparan refresh',
        () async {
      final seenAuth = <String?>[];
      final client = MockClient((request) async {
        seenAuth.add(request.headers['Authorization']);
        return _jsonResponse({'detail': 'invalid'}, 401);
      });

      final apiClient = ApiClient(client: client);
      apiClient.setAuthToken('old-token');
      var refreshCalls = 0;
      apiClient.onUnauthorized = () async {
        refreshCalls++;
        return 'new-token';
      };

      final publicUrls = [
        ApiEndpoints.login,
        ApiEndpoints.register,
        ApiEndpoints.refresh,
        ApiEndpoints.forgotPassword,
        ApiEndpoints.resetPassword,
      ];
      for (final url in publicUrls) {
        await expectLater(
          () => apiClient.post('$url/', body: {'x': 'y'}),
          throwsA(isA<ApiException>()),
        );
      }

      expect(refreshCalls, 0);
      expect(seenAuth, List<String?>.filled(publicUrls.length, null));
    });

    test('fallo de refresh devuelve 401 original sin entrar en bucle',
        () async {
      var calls = 0;
      var refreshCalls = 0;
      final client = MockClient((request) async {
        calls++;
        return _jsonResponse({'detail': 'unauthorized'}, 401);
      });

      final apiClient = ApiClient(client: client);
      apiClient.setAuthToken('expired');
      apiClient.onUnauthorized = () async {
        refreshCalls++;
        return null;
      };

      await expectLater(
        () => apiClient.get(ApiEndpoints.me),
        throwsA(
          isA<ApiException>().having((e) => e.statusCode, 'statusCode', 401),
        ),
      );
      expect(calls, 1);
      expect(refreshCalls, 1);
    });

    test(
        'restoreSession no sobrescribe tokens recién rotados durante getProfile',
        () async {
      final local = _InMemoryLocalDataSource()
        ..token = 'old-access'
        ..refreshToken = 'old-refresh'
        ..user = sampleUser;

      final client = MockClient((request) async {
        if (request.url.path.endsWith('/users/me')) {
          if (request.headers['Authorization'] == 'Bearer old-access') {
            return _jsonResponse({'detail': 'expired'}, 401);
          }
          return _jsonResponse(sampleUser.toJson(), 200);
        }
        if (request.url.path.endsWith('/auth/refresh')) {
          expect(request.headers['Authorization'], isNull);
          return _jsonResponse({
            'access_token': 'new-access',
            'refresh_token': 'new-refresh',
            'user': sampleUser.toJson(),
          }, 200);
        }
        return _jsonResponse({}, 404);
      });

      final apiClient = ApiClient(client: client);
      final repo = AuthRepository(
        remoteDataSource: AuthRemoteDataSourceImpl(apiClient: apiClient),
        localDataSource: local,
        apiClient: apiClient,
      );

      final restored = await repo.restoreSession();
      expect(restored?.id, sampleUser.id);
      expect(local.token, 'new-access');
      expect(local.refreshToken, 'new-refresh');
    });

    for (final status in [400, 401, 403]) {
      test(
          '$status en /auth/refresh ejecuta logout y onSessionExpired exactamente 1 vez',
          () async {
        final local = _InMemoryLocalDataSource()
          ..token = 'expired-access'
          ..refreshToken = 'revoked-refresh'
          ..user = sampleUser;

        var refreshCalls = 0;
        final client = MockClient((request) async {
          if (request.url.path.endsWith('/auth/refresh')) {
            refreshCalls++;
            return _jsonResponse({'detail': 'revoked'}, status);
          }
          return _jsonResponse({'detail': 'expired'}, 401);
        });

        final apiClient = ApiClient(client: client);
        var expiredCount = 0;
        final repo = AuthRepository(
          remoteDataSource: AuthRemoteDataSourceImpl(apiClient: apiClient),
          localDataSource: local,
          apiClient: apiClient,
          onSessionExpired: () => expiredCount++,
        );

        final restored = await repo.restoreSession();
        expect(restored, isNull);
        expect(local.cleared, isTrue);
        expect(refreshCalls, 1);
        expect(expiredCount, 1);
      });
    }

    test('error 500 o de red en /auth/refresh no cierra la sesión', () async {
      for (final isNetworkError in [false, true]) {
        final local = _InMemoryLocalDataSource()
          ..token = 'expired-access'
          ..refreshToken = 'valid-refresh'
          ..user = sampleUser;

        final client = MockClient((request) async {
          if (request.url.path.endsWith('/auth/refresh')) {
            if (isNetworkError) throw http.ClientException('offline');
            return _jsonResponse({'detail': 'server error'}, 500);
          }
          return _jsonResponse({'detail': 'expired'}, 401);
        });

        final apiClient = ApiClient(client: client);
        var expiredCount = 0;
        final repo = AuthRepository(
          remoteDataSource: AuthRemoteDataSourceImpl(apiClient: apiClient),
          localDataSource: local,
          apiClient: apiClient,
          onSessionExpired: () => expiredCount++,
        );

        final restored = await repo.restoreSession();
        expect(restored, isNull);
        expect(local.cleared, isFalse);
        expect(local.refreshToken, 'valid-refresh');
        expect(expiredCount, 0);
      }
    });
  });

  group('2. Limpieza de RecordsProvider al cerrar o cambiar sesión', () {
    test('logout y login limpian récords en memoria', () async {
      final initialRecord = PersonalRecord(
        id: 'r1',
        exerciseName: 'Sentadilla',
        weightKg: 100,
        reps: 5,
        date: DateTime(2026, 1, 10),
      );
      final recordsProvider = RecordsProvider(
        exerciseDataSource: _CompleterExerciseDataSource(),
        initialRecords: [initialRecord],
      );
      final authProvider = AuthProvider(
        repository: _FakeAuthRepository(
          remoteDataSource: _StubAuthRemote(),
          localDataSource: _InMemoryLocalDataSource(),
          apiClient: ApiClient(),
        ),
        onSessionCleared: recordsProvider.clear,
      );

      expect(recordsProvider.records, hasLength(1));
      await authProvider.logout();
      expect(recordsProvider.records, isEmpty);
      expect(recordsProvider.progressionGroups, isEmpty);

      await recordsProvider.addRecord(initialRecord);
      expect(recordsProvider.records, hasLength(1));
      await authProvider.login('a@b.com', 'Secret1!');
      expect(recordsProvider.records, isEmpty);
    });

    test(
        'loadRecords, addRecord y searchExercises en vuelo se descartan tras clear',
        () async {
      final recordDs = _CompleterRecordDataSource()
        ..recordsCompleter = Completer<List<PersonalRecord>>()
        ..progressionCompleter = Completer<List<ProgressionGroup>>()
        ..createCompleter = Completer<PersonalRecord>();
      final exerciseDs = _CompleterExerciseDataSource()
        ..completer = Completer<List<Exercise>>();
      final recordsProvider = RecordsProvider(
        exerciseDataSource: exerciseDs,
        recordDataSource: recordDs,
      );

      final loadFuture = recordsProvider.loadRecords();
      final addFuture = recordsProvider.addRecord(
        PersonalRecord(
          id: 'stale-add',
          exerciseName: 'Peso Muerto',
          weightKg: 140,
          reps: 5,
          date: DateTime(2026, 2, 1),
        ),
      );
      final searchFuture = recordsProvider.searchExercises('Sentadilla');

      recordsProvider.clear();
      expect(recordsProvider.isLoading, isFalse);
      expect(recordsProvider.isActionLoading, isFalse);
      expect(recordsProvider.isSearchingExercises, isFalse);

      recordDs.recordsCompleter!.complete([
        PersonalRecord(
          id: 'stale-1',
          exerciseName: 'Press Banca',
          weightKg: 80,
          reps: 5,
          date: DateTime(2026, 2, 1),
        ),
      ]);
      recordDs.progressionCompleter!.complete([]);
      recordDs.createCompleter!.complete(
        PersonalRecord(
          id: 'stale-add',
          exerciseName: 'Peso Muerto',
          weightKg: 140,
          reps: 5,
          date: DateTime(2026, 2, 1),
        ),
      );
      exerciseDs.completer!.complete([
        const Exercise(id: 'ex-1', name: 'Sentadilla'),
      ]);

      await loadFuture;
      expect(await addFuture, isFalse);
      expect(await searchFuture, isEmpty);
      expect(recordsProvider.records, isEmpty);
      expect(recordsProvider.progressionGroups, isEmpty);
      expect(recordsProvider.isLoading, isFalse);
      expect(recordsProvider.isActionLoading, isFalse);
      expect(recordsProvider.isSearchingExercises, isFalse);
    });
  });

  group('3. Sanitización de URLs, AuthWrapper y AppShell', () {
    test(
        'elimina tokens sensibles, preserva params repetidos y tolera fragmentos malformados',
        () {
      expect(tryParseUrlFragment('seccion-inicio'), isEmpty);
      expect(tryParseUrlFragment('a=100%'), isEmpty);
      expect(
        recoveryLinkErrorMessage(Uri.parse('https://forgia.app/#a=100%')),
        isNull,
      );

      final malformedSensitive = Uri.parse(
        'https://forgia.app/#access_token=abc%ZZ',
      );
      expect(sanitizeBrowserUri(malformedSensitive).fragment, isEmpty);

      final dirty = Uri.parse(
        'https://forgia.app/reset-password?code=pkce123&error_code=otp_expired&tag=a&tag=b'
        '#access_token=jwt&refresh_token=ref&provider_token=pt&type=recovery&tab=info',
      );
      final cleanKeepFlow = sanitizeBrowserUri(dirty);
      expect(cleanKeepFlow.queryParametersAll, {'tag': ['a', 'b']});
      expect(cleanKeepFlow.fragment, 'tab=info');

      final cleanAll = sanitizeBrowserUri(dirty, removeFlowParams: true);
      expect(cleanAll.path, '/');
      expect(cleanAll.queryParametersAll, {'tag': ['a', 'b']});
      expect(cleanAll.fragment, 'tab=info');
    });

    testWidgets(
      'AuthWrapper mantiene ResetPasswordScreen después de limpiar tokens',
      (tester) async {
        final scrubbedUrls = <String>[];
        BrowserUrlCleaner.debugUrlReplacer = scrubbedUrls.add;

        final repo = _FakeAuthRepository(
          remoteDataSource: _StubAuthRemote(),
          localDataSource: _InMemoryLocalDataSource(),
          apiClient: ApiClient(),
        )..callbackUser = sampleUser;
        final authProvider = AuthProvider(repository: repo);

        final recoveryUri = Uri.parse(
          'https://forgia.app/#access_token=secret&refresh_token=ref&type=recovery',
        );

        await tester.pumpWidget(
          ChangeNotifierProvider<AuthProvider>.value(
            value: authProvider,
            child: MaterialApp(home: AuthWrapper(initialUri: recoveryUri)),
          ),
        );
        await tester.pumpAndSettle();

        expect(find.byType(ResetPasswordScreen), findsOneWidget);
        expect(scrubbedUrls, ['/']);
      },
    );

    testWidgets('AppShell limpia relationship_token antes de ejecutar el POST',
        (tester) async {
      final events = <String>[];
      BrowserUrlCleaner.debugUrlReplacer = (url) => events.add('scrub:$url');

      final apiClient = _RecordingApiClient()
        ..onPost = (url) => events.add('post:$url');
      final repo = _FakeAuthRepository(
        remoteDataSource: _StubAuthRemote(),
        localDataSource: _InMemoryLocalDataSource(),
        apiClient: apiClient,
      )..sessionUser = sampleUser;
      final authProvider = AuthProvider(repository: repo);
      await authProvider.checkAuthStatus();

      final unlinkUri = Uri.parse(
        'https://forgia.app/?relationship_flow=unlink&relationship_token=tok-123&view=ok',
      );

      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider<AuthProvider>.value(value: authProvider),
            Provider<ApiClient>.value(value: apiClient),
            Provider<SponsorRemoteDataSource>.value(
              value: _FakeSponsorDataSource(),
            ),
          ],
          child: MaterialApp(home: AppShell(initialUri: unlinkUri)),
        ),
      );
      await tester.pumpAndSettle();

      expect(events.first, 'scrub:/?view=ok');
      expect(
        events.last,
        'post:${ApiEndpoints.trainerConfirmUnlink}',
      );
    });
  });

  group('4. AuthLocalDataSourceImpl con SecureTokenStore', () {
    test('guarda tokens solo en almacenamiento seguro y limpia refresh nulo',
        () async {
      SharedPreferences.setMockInitialValues({
        'mio_auth_token': 'legacy-plain-token',
        'mio_refresh_token': 'legacy-plain-refresh',
      });
      final secureStore = _InMemorySecureStore();
      final ds = AuthLocalDataSourceImpl(secureStore: secureStore);

      await ds.saveSession(
        token: 'secure-access',
        refreshToken: 'secure-refresh',
        user: sampleUser,
      );

      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getString('mio_auth_token'), isNull);
      expect(prefs.getString('mio_refresh_token'), isNull);
      expect(prefs.getString('mio_user_data'), isNotNull);
      expect(secureStore.values['mio_auth_token'], 'secure-access');
      expect(secureStore.values['mio_refresh_token'], 'secure-refresh');

      await ds.saveSession(
        token: 'access-no-refresh',
        refreshToken: null,
        user: sampleUser,
      );
      expect(secureStore.values['mio_auth_token'], 'access-no-refresh');
      expect(secureStore.values.containsKey('mio_refresh_token'), isFalse);

      await ds.clearSession();
      expect(secureStore.values, isEmpty);
      expect(prefs.getString('mio_user_data'), isNull);
    });

    test('migra tokens legacy desde SharedPreferences y elimina texto plano',
        () async {
      SharedPreferences.setMockInitialValues({
        'mio_auth_token': 'legacy-access',
        'mio_refresh_token': 'legacy-refresh',
      });
      final secureStore = _InMemorySecureStore();
      final ds = AuthLocalDataSourceImpl(secureStore: secureStore);

      expect(await ds.getToken(), 'legacy-access');
      expect(await ds.getRefreshToken(), 'legacy-refresh');

      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getString('mio_auth_token'), isNull);
      expect(prefs.getString('mio_refresh_token'), isNull);
      expect(secureStore.values['mio_auth_token'], 'legacy-access');
      expect(secureStore.values['mio_refresh_token'], 'legacy-refresh');
    });

    test('maneja errores de lectura, escritura y borrado en SecureTokenStore',
        () async {
      SharedPreferences.setMockInitialValues({
        'mio_auth_token': 'legacy-fallback',
      });
      final secureStore = _InMemorySecureStore()
        ..failRead = true
        ..failWrite = true
        ..failDelete = true;
      final ds = AuthLocalDataSourceImpl(secureStore: secureStore);

      expect(await ds.getToken(), 'legacy-fallback');
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getString('mio_auth_token'), 'legacy-fallback');

      await ds.clearSession();
      expect(prefs.getString('mio_auth_token'), isNull);
    });
  });

  group('5. DashboardScreen evita request innecesario para atletas', () {
    testWidgets('athlete hace 0 llamadas a /trainers/athletes; coach sí llama',
        (tester) async {
      final athleteApi = _RecordingApiClient();
      final athleteRepo = _FakeAuthRepository(
        remoteDataSource: _StubAuthRemote(),
        localDataSource: _InMemoryLocalDataSource(),
        apiClient: athleteApi,
      )..sessionUser = sampleUser;
      final athleteAuth = AuthProvider(repository: athleteRepo);
      await athleteAuth.checkAuthStatus();

      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider<AuthProvider>.value(value: athleteAuth),
            Provider<ApiClient>.value(value: athleteApi),
            Provider<SponsorRemoteDataSource>.value(
              value: _FakeSponsorDataSource(),
            ),
          ],
          child: const MaterialApp(home: DashboardScreen()),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        athleteApi.getUrls.where((u) => u.contains('/trainers/athletes')),
        isEmpty,
      );

      final coachApi = _RecordingApiClient();
      final coachRepo = _FakeAuthRepository(
        remoteDataSource: _StubAuthRemote(),
        localDataSource: _InMemoryLocalDataSource(),
        apiClient: coachApi,
      )..sessionUser = const UserModel(
          id: 'coach-1',
          email: 'coach@forgia.app',
          firstName: 'Carlos',
          lastName: 'Diaz',
          role: 'coach',
        );
      final coachAuth = AuthProvider(repository: coachRepo);
      await coachAuth.checkAuthStatus();

      await tester.pumpWidget(
        MultiProvider(
          key: const ValueKey('coach-dashboard'),
          providers: [
            ChangeNotifierProvider<AuthProvider>.value(value: coachAuth),
            Provider<ApiClient>.value(value: coachApi),
            Provider<SponsorRemoteDataSource>.value(
              value: _FakeSponsorDataSource(),
            ),
          ],
          child: const MaterialApp(home: DashboardScreen()),
        ),
      );
      await tester.pumpAndSettle();
      expect(
        coachApi.getUrls.where((u) => u.contains('/trainers/athletes')),
        isNotEmpty,
      );
    });
  });
}
