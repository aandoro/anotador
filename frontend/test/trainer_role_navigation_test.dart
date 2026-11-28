import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:mio_app/core/layout/app_shell.dart';
import 'package:mio_app/core/network/api_client.dart';
import 'package:mio_app/features/auth/data/models/user_model.dart';
import 'package:mio_app/features/auth/data/repositories/auth_repository.dart';
import 'package:mio_app/features/auth/presentation/providers/auth_provider.dart';

class _UnusedAuthRepository implements AuthRepository {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _StaticAuthProvider extends AuthProvider {
  final UserModel user;

  _StaticAuthProvider(this.user) : super(repository: _UnusedAuthRepository());

  @override
  UserModel? get currentUser => user;
}

class _FakeApiClient extends ApiClient {
  @override
  Future<dynamic> get(String url, {Map<String, String>? headers}) async => [];
}

void main() {
  Widget appFor(String role) {
    final provider = _StaticAuthProvider(
      UserModel(
        id: 'user-1',
        email: 'user@example.com',
        firstName: 'Test',
        lastName: 'User',
        role: role,
      ),
    );
    return MultiProvider(
      providers: [
        ChangeNotifierProvider<AuthProvider>.value(value: provider),
        Provider<ApiClient>.value(value: _FakeApiClient()),
      ],
      child: const MaterialApp(home: AppShell()),
    );
  }

  testWidgets('trainer sees the athlete destination but not personal records', (tester) async {
    await tester.pumpWidget(appFor('trainer'));
    await tester.pumpAndSettle();

    expect(find.text('Atletas'), findsOneWidget);
    expect(find.text('Records'), findsNothing);
    expect(find.text('Buscar por correo exacto'), findsOneWidget);
  });

  testWidgets('athlete sees personal records and trainer relationship destination', (tester) async {
    await tester.pumpWidget(appFor('athlete'));
    await tester.pumpAndSettle();

    expect(find.text('Records'), findsOneWidget);
    expect(find.text('Entrenador'), findsOneWidget);
    expect(find.text('Buscar por correo exacto'), findsNothing);
  });
}
