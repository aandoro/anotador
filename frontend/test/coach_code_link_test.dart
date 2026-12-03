import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/features/auth/data/datasources/auth_local_datasource.dart';
import 'package:forgialab_app/features/auth/data/datasources/auth_remote_datasource.dart';
import 'package:forgialab_app/features/auth/data/models/user_model.dart';
import 'package:forgialab_app/features/auth/data/repositories/auth_repository.dart';
import 'package:forgialab_app/features/auth/presentation/providers/auth_provider.dart';
import 'package:forgialab_app/features/profile/presentation/screens/profile_screen.dart';
import 'package:provider/provider.dart';

class _AthleteRepository implements AuthRepository {
  @override
  late final AuthRemoteDataSource remoteDataSource;
  @override
  late final AuthLocalDataSource localDataSource;
  @override
  late final ApiClient apiClient;

  @override
  Future<UserModel?> restoreSession() async => const UserModel(
        id: 'athlete-1',
        email: 'athlete@example.com',
        firstName: 'Ari',
        lastName: 'Athlete',
        role: 'athlete',
      );

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  testWidgets('athlete links immediately using the entered coach code', (tester) async {
    Map<String, dynamic>? sentBody;
    final api = ApiClient(
      client: MockClient((request) async {
        expect(request.method, 'POST');
        expect(request.url.path, endsWith('/trainers/link'));
        sentBody = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response('{}', 200, headers: {'content-type': 'application/json'});
      }),
    );
    final auth = AuthProvider(repository: _AthleteRepository());
    await auth.checkAuthStatus();

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider<AuthProvider>.value(value: auth),
          Provider<ApiClient>.value(value: api),
        ],
        child: const MaterialApp(home: ProfileScreen()),
      ),
    );
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Código de entrenador'),
      'MIO-A1B2C3D4',
    );
    await tester.tap(find.text('Vincular entrenador'));
    await tester.pumpAndSettle();

    expect(sentBody, {'coach_code': 'MIO-A1B2C3D4'});
    expect(find.text('Entrenador vinculado correctamente.'), findsOneWidget);
    api.close();
  });
}
