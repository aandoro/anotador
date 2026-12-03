import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/features/trainer/presentation/screens/trainer_athletes_screen.dart';
import 'package:provider/provider.dart';

class _RelationshipApi extends ApiClient {
  @override
  Future<dynamic> get(String url, {Map<String, String>? headers}) async => [
        {
          'id': 'athlete-1',
          'first_name': 'Ari',
          'last_name': 'Athlete',
          'relationship_id': 'relationship-1',
          'unlink_pending': false,
        },
      ];
}

void main() {
  testWidgets('coach sees linked athletes without public search or invitations', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Provider<ApiClient>.value(
          value: _RelationshipApi(),
          child: const TrainerAthletesScreen(),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Ari Athlete'), findsOneWidget);
    expect(find.byType(TextField), findsNothing);
    expect(find.text('Enviar invitaciones'), findsNothing);
  });
}
