import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:mio_app/core/network/api_client.dart';
import 'package:mio_app/features/trainer/presentation/screens/trainer_athletes_screen.dart';
import 'package:provider/provider.dart';

void main() {
  testWidgets(
    'searches by name, selects an athlete, and sends invitation by id',
    (tester) async {
      final invitationBodies = <Map<String, dynamic>>[];
      final apiClient = ApiClient(
        client: MockClient((request) async {
          if (request.method == 'GET' &&
              request.url.path.endsWith('/trainers/athletes')) {
            return http.Response('[]', 200);
          }
          if (request.method == 'GET' &&
              request.url.path.endsWith('/trainers/search')) {
            final query = request.url.queryParameters['q'];
            expect(query!.length, greaterThanOrEqualTo(3));
            return http.Response(
              jsonEncode({
                'athletes': query == 'ari'
                    ? [
                        {
                          'id': 'athlete-id',
                          'first_name': 'Ari',
                          'last_name': 'Athlete',
                          'profile_image_url': null,
                        },
                      ]
                    : [],
              }),
              200,
              headers: {'content-type': 'application/json'},
            );
          }
          if (request.method == 'POST' &&
              request.url.path.endsWith('/trainers/invitations')) {
            invitationBodies.add(
              jsonDecode(request.body) as Map<String, dynamic>,
            );
            return http.Response(
              jsonEncode({
                'message': 'El servidor de correo aceptó la invitación.',
              }),
              202,
              headers: {'content-type': 'application/json'},
            );
          }
          return http.Response('Not found', 404);
        }),
      );

      await tester.pumpWidget(
        MaterialApp(
          home: Provider<ApiClient>.value(
            value: apiClient,
            child: const TrainerAthletesScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.enterText(find.byType(TextField), 'ari');
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();

      expect(find.text('Ari Athlete'), findsOneWidget);
      await tester.tap(find.text('Ari Athlete'));
      await tester.pumpAndSettle();
      expect(tester.widget<TextField>(find.byType(TextField)).controller!.text, isEmpty);
      expect(find.text('Ari Athlete'), findsOneWidget);
      expect(find.text('Destinatarios seleccionados'), findsOneWidget);
      expect(find.text('Enviar invitaciones'), findsOneWidget);

      await tester.tap(find.text('Enviar invitaciones'));
      await tester.pumpAndSettle();

      expect(invitationBodies, [
        {'athlete_id': 'athlete-id'},
      ]);
      expect(
        find.text('El servidor de correo aceptó la invitación.'),
        findsOneWidget,
      );

      const newEmail = 'new-athlete@example.com';
      await tester.enterText(find.byType(TextField), newEmail);
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
      expect(find.text(newEmail), findsOneWidget);
      await tester.tap(find.text(newEmail));
      await tester.pumpAndSettle();
      expect(tester.widget<TextField>(find.byType(TextField)).controller!.text, isEmpty);
      expect(find.text(newEmail), findsOneWidget);
      await tester.tap(find.text('Enviar invitaciones'));
      await tester.pumpAndSettle();
      expect(invitationBodies.last, {'email': newEmail});
      apiClient.close();
    },
  );
}
