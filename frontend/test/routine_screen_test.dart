import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/core/widgets/routine_table.dart';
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
  testWidgets('shows a tabular routine with set columns', (tester) async {
    await tester.pumpWidget(
      Provider<ApiClient>.value(
        value: _RoutineApiClient(),
        child: const MaterialApp(home: RoutineScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Semana'), findsOneWidget);
    expect(find.text('Día'), findsOneWidget);
    expect(find.text('Sesión'), findsOneWidget);
    expect(find.text('Serie 1'), findsOneWidget);
    expect(find.text('Serie 2'), findsOneWidget);
    expect(find.text('Press banca con barra'), findsOneWidget);
    expect(find.text('75 · 8 · 7'), findsOneWidget);
    expect(find.text('77.5 · 8 · 8'), findsOneWidget);
  });

  testWidgets('routine table exposes row editing and removal actions', (tester) async {
    var editedIndex = -1;
    var removedIndex = -1;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: RoutineTable(
            exercises: const [
              {
                'week_number': 1,
                'day_number': 1,
                'day': 'LUNES - PUSH',
                'sort_order': 1,
                'exercise_name': 'Press banca con barra',
                'sets': 1,
                'weight_kg': 75,
                'repetitions': 8,
              },
            ],
            onEdit: (index) => editedIndex = index,
            onRemove: (index) => removedIndex = index,
          ),
        ),
      ),
    );

    await tester.tap(find.byTooltip('Editar ejercicio'));
    await tester.pump();
    await tester.tap(find.byTooltip('Quitar ejercicio'));
    await tester.pump();

    expect(editedIndex, 0);
    expect(removedIndex, 0);
  });
}
