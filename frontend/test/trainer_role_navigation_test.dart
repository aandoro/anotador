import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:forgialab_app/core/layout/app_shell.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/features/auth/data/models/user_model.dart';
import 'package:forgialab_app/features/auth/data/repositories/auth_repository.dart';
import 'package:forgialab_app/features/auth/presentation/providers/auth_provider.dart';
import 'package:forgialab_app/features/dashboard/data/datasources/sponsor_remote_data_source.dart';
import 'package:forgialab_app/features/dashboard/domain/entities/sponsor.dart';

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
  Future<dynamic> get(String url, {Map<String, String>? headers}) async =>
      url.endsWith('/trainers/routine/active') ? null : [];
}

class _FakeSponsorDataSource implements SponsorRemoteDataSource {
  @override
  Future<Sponsor?> fetchActiveSponsor() async => null;

  @override
  Future<void> registerClick(String sponsorId) async {}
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
        Provider<SponsorRemoteDataSource>.value(value: _FakeSponsorDataSource()),
      ],
      child: const MaterialApp(home: AppShell()),
    );
  }

  testWidgets('coach sees the athlete destination but not personal records', (tester) async {
    await tester.pumpWidget(appFor('coach'));
    await tester.pumpAndSettle();

    expect(find.text('Atletas'), findsOneWidget);
    expect(find.text('Records'), findsNothing);
    expect(find.text('Rutina'), findsNothing);
    expect(find.text('Buscar por correo exacto'), findsNothing);
  });

  testWidgets('athlete sees personal records and trainer relationship destination', (tester) async {
    await tester.pumpWidget(appFor('athlete'));
    await tester.pumpAndSettle();

    expect(find.text('Records'), findsOneWidget);
    expect(find.text('Rutina'), findsOneWidget);
    expect(find.text('Entrenador'), findsOneWidget);
    expect(find.text('Buscar por correo exacto'), findsNothing);
  });
}
