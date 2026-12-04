import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/features/records/presentation/screens/routine_screen.dart';

class _RoutineApiClient extends ApiClient {
  @override
  Future<dynamic> get(String url, {Map<String, String>? headers}) async => {
        'version_number': 2,
        'exercises': [
          {
            'week_number': 1,
            'day_number': 1,
            'day': 'LUNES - PUSH',
            'sort_order': 1,
            'exercise_name': 'Press banca con barra',
            'rest_seconds': 120,
            'warmup_notes': 'Movilidad',
            'set_details': [
              {
                'set_number': 1,
                'weight_kg': 75,
                'repetitions': 8,
                'rir_rpe': 7,
              },
              {
                'set_number': 2,
                'weight_kg': 77.5,
                'repetitions': 8,
                'rir_rpe': 8,
              },
            ],
          },
        ],
      };
}

void main() {
  testWidgets('shows week, day, warm-up, and each set prescription', (tester) async {
    await tester.pumpWidget(
      Provider<ApiClient>.value(
        value: _RoutineApiClient(),
        child: const MaterialApp(home: RoutineScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Semana 1'), findsOneWidget);
    expect(find.text('Día 1 · LUNES - PUSH'), findsOneWidget);
    expect(find.text('Entrada en calor'), findsOneWidget);
    expect(find.text('Movilidad'), findsOneWidget);
    expect(find.text('Serie 1: 75 kg × 8 · RPE 7'), findsOneWidget);
    expect(find.text('Serie 2: 77.5 kg × 8 · RPE 8'), findsOneWidget);
  });
}
