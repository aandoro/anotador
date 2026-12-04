import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/core/widgets/routine_table.dart';
import 'package:forgialab_app/features/records/presentation/screens/routine_screen.dart';
import 'package:forgialab_app/features/trainer/presentation/screens/trainer_athletes_screen.dart';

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

Map<String, dynamic> _exercise({
  required int weekNumber,
  required int dayNumber,
  required String day,
  required int sortOrder,
  required String name,
  int setCount = 2,
}) {
  return {
    'week_number': weekNumber,
    'day_number': dayNumber,
    'day': day,
    'sort_order': sortOrder,
    'exercise_name': name,
    'rest_seconds': 90,
    'warmup_notes': 'Movilidad',
    'notes': 'Controlar excéntrica',
    'set_details': List.generate(
      setCount,
      (index) => {
        'set_number': index + 1,
        'weight_kg': 60 + index * 5,
        'repetitions': 8,
        'rir_rpe': 8,
      },
    ),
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

    expect(find.text('Rutina activa · Semana 1'), findsOneWidget);
    expect(find.text('Día 1 · LUNES - PUSH'), findsOneWidget);
    expect(find.text('1 ejercicio'), findsOneWidget);
    expect(find.text('Semana'), findsNothing);
    expect(find.text('Día'), findsNothing);
    expect(find.text('Sesión'), findsNothing);
    expect(find.byType(ChoiceChip), findsNothing);
    expect(find.text('Serie 1'), findsOneWidget);
    expect(find.text('Serie 2'), findsOneWidget);
    expect(find.text('Press banca con barra'), findsOneWidget);
    expect(find.text('75 · 8 · 7'), findsOneWidget);
    expect(find.text('77.5 · 8 · 8'), findsOneWidget);
  });

  testWidgets('routine table exposes row editing and removal actions',
      (tester) async {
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

    final editButton = find.byTooltip('Editar ejercicio');
    await tester.ensureVisible(editButton);
    await tester.tap(editButton);
    await tester.pump();

    final removeButton = find.byTooltip('Quitar ejercicio');
    await tester.ensureVisible(removeButton);
    await tester.tap(removeButton);
    await tester.pump();

    expect(editedIndex, 0);
    expect(removedIndex, 0);
  });

  testWidgets(
      'expands first session by default, toggles sessions independently and computes setCount locally',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1000));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final exercises = [
      _exercise(
        weekNumber: 1,
        dayNumber: 1,
        day: 'LUNES - PUSH',
        sortOrder: 1,
        name: 'Press banca',
        setCount: 2,
      ),
      _exercise(
        weekNumber: 1,
        dayNumber: 2,
        day: 'MIÉRCOLES - PULL',
        sortOrder: 1,
        name: 'Dominadas',
        setCount: 4,
      ),
      _exercise(
        weekNumber: 1,
        dayNumber: 2,
        day: 'MIÉRCOLES - PULL',
        sortOrder: 2,
        name: 'Remo con barra',
        setCount: 3,
      ),
    ];

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ListView(
            padding: const EdgeInsets.all(16),
            children: [RoutineTable(exercises: exercises)],
          ),
        ),
      ),
    );

    expect(find.text('Día 1 · LUNES - PUSH'), findsOneWidget);
    expect(find.text('1 ejercicio'), findsOneWidget);
    expect(find.text('Día 2 · MIÉRCOLES - PULL'), findsOneWidget);
    expect(find.text('2 ejercicios'), findsOneWidget);

    expect(find.text('Press banca'), findsOneWidget);
    expect(find.text('Dominadas'), findsNothing);
    expect(find.text('Remo con barra'), findsNothing);
    expect(find.text('Serie 1'), findsOneWidget);
    expect(find.text('Serie 2'), findsOneWidget);
    expect(find.text('Serie 3'), findsNothing);
    expect(find.text('Serie 4'), findsNothing);

    await tester.tap(find.text('Día 2 · MIÉRCOLES - PULL'));
    await tester.pump();

    expect(find.text('Press banca'), findsOneWidget);
    expect(find.text('Dominadas'), findsOneWidget);
    expect(find.text('Remo con barra'), findsOneWidget);

    final tables = tester.widgetList<DataTable>(find.byType(DataTable)).toList();
    expect(tables, hasLength(2));
    // Orden, Ejercicio, Descanso, Serie 1..N, Entrada en calor, Notas => 5 + N
    expect(tables[0].columns, hasLength(7));
    expect(tables[1].columns, hasLength(9));
    expect(find.text('Serie 1'), findsNWidgets(2));
    expect(find.text('Serie 2'), findsNWidgets(2));
    expect(find.text('Serie 3'), findsOneWidget);
    expect(find.text('Serie 4'), findsOneWidget);

    await tester.tap(find.text('Día 1 · LUNES - PUSH'));
    await tester.pump();

    expect(find.text('Press banca'), findsNothing);
    expect(find.text('Dominadas'), findsOneWidget);
    expect(find.text('Remo con barra'), findsOneWidget);
  });

  testWidgets(
      'displays week ChoiceChips for multi-week routines and switches weeks',
      (tester) async {
    final weekChanges = <int>[];
    final exercises = [
      _exercise(
        weekNumber: 1,
        dayNumber: 1,
        day: 'LUNES - W1',
        sortOrder: 1,
        name: 'Press banca W1',
      ),
      _exercise(
        weekNumber: 1,
        dayNumber: 2,
        day: 'MIÉRCOLES - W1',
        sortOrder: 1,
        name: 'Sentadilla W1',
      ),
      _exercise(
        weekNumber: 2,
        dayNumber: 1,
        day: 'LUNES - W2',
        sortOrder: 1,
        name: 'Press inclinado W2',
      ),
      _exercise(
        weekNumber: 2,
        dayNumber: 2,
        day: 'JUEVES - W2',
        sortOrder: 1,
        name: 'Peso muerto W2',
      ),
    ];

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              RoutineTable(
                exercises: exercises,
                onWeekChanged: weekChanges.add,
              ),
            ],
          ),
        ),
      ),
    );

    expect(find.text('Rutina activa · Semana 1'), findsOneWidget);
    expect(find.byType(ChoiceChip), findsNWidgets(2));
    expect(find.text('Semana 1'), findsOneWidget);
    expect(find.text('Semana 2'), findsOneWidget);
    expect(find.text('Día 1 · LUNES - W1'), findsOneWidget);
    expect(find.text('Press banca W1'), findsOneWidget);
    expect(find.text('Sentadilla W1'), findsNothing);
    expect(find.text('Día 1 · LUNES - W2'), findsNothing);
    expect(find.text('Press inclinado W2'), findsNothing);

    await tester.tap(find.widgetWithText(ChoiceChip, 'Semana 2'));
    await tester.pump();

    expect(weekChanges, [2]);
    expect(find.text('Rutina activa · Semana 2'), findsOneWidget);
    expect(find.text('Rutina activa · Semana 1'), findsNothing);
    expect(find.text('Día 1 · LUNES - W2'), findsOneWidget);
    expect(find.text('Día 2 · JUEVES - W2'), findsOneWidget);
    expect(find.text('Press inclinado W2'), findsOneWidget);
    expect(find.text('Peso muerto W2'), findsNothing);
    expect(find.text('Día 1 · LUNES - W1'), findsNothing);
    expect(find.text('Press banca W1'), findsNothing);
  });

  testWidgets(
      'preserves original indices in onEdit and onRemove across unsorted weeks, days and sort_order',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1600, 1200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final editedIndices = <int>[];
    final removedIndices = <int>[];
    final exercises = [
      // index 0
      _exercise(
        weekNumber: 2,
        dayNumber: 1,
        day: 'SESIÓN W2 D1',
        sortOrder: 2,
        name: 'Remo con barra',
      ),
      // index 1
      _exercise(
        weekNumber: 1,
        dayNumber: 2,
        day: 'SESIÓN W1 D2',
        sortOrder: 1,
        name: 'Sentadilla trasera',
      ),
      // index 2
      _exercise(
        weekNumber: 1,
        dayNumber: 1,
        day: 'SESIÓN W1 D1',
        sortOrder: 2,
        name: 'Aperturas con mancuernas',
      ),
      // index 3
      _exercise(
        weekNumber: 1,
        dayNumber: 1,
        day: 'SESIÓN W1 D1',
        sortOrder: 1,
        name: 'Press banca con barra',
      ),
      // index 4
      _exercise(
        weekNumber: 2,
        dayNumber: 1,
        day: 'SESIÓN W2 D1',
        sortOrder: 1,
        name: 'Peso muerto rumano',
      ),
    ];

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              RoutineTable(
                exercises: exercises,
                onEdit: editedIndices.add,
                onRemove: removedIndices.add,
              ),
            ],
          ),
        ),
      ),
    );

    expect(
      tester.getTopLeft(find.text('Press banca con barra')).dy,
      lessThan(tester.getTopLeft(find.text('Aperturas con mancuernas')).dy),
    );

    final w1d1Card = find.byKey(const ValueKey('routine_session_1_1'));
    final w1d1Edit0 = find
        .descendant(of: w1d1Card, matching: find.byTooltip('Editar ejercicio'))
        .at(0);
    final w1d1Remove1 = find
        .descendant(of: w1d1Card, matching: find.byTooltip('Quitar ejercicio'))
        .at(1);

    await tester.ensureVisible(w1d1Edit0);
    await tester.tap(w1d1Edit0);
    await tester.pump();
    await tester.ensureVisible(w1d1Remove1);
    await tester.tap(w1d1Remove1);
    await tester.pump();

    await tester.tap(find.text('Día 2 · SESIÓN W1 D2'));
    await tester.pump();

    final w1d2Card = find.byKey(const ValueKey('routine_session_1_2'));
    final w1d2Edit = find.descendant(
      of: w1d2Card,
      matching: find.byTooltip('Editar ejercicio'),
    );
    final w1d2Remove = find.descendant(
      of: w1d2Card,
      matching: find.byTooltip('Quitar ejercicio'),
    );

    await tester.ensureVisible(w1d2Edit);
    await tester.tap(w1d2Edit);
    await tester.pump();
    await tester.ensureVisible(w1d2Remove);
    await tester.tap(w1d2Remove);
    await tester.pump();

    await tester.tap(find.widgetWithText(ChoiceChip, 'Semana 2'));
    await tester.pump();

    expect(
      tester.getTopLeft(find.text('Peso muerto rumano')).dy,
      lessThan(tester.getTopLeft(find.text('Remo con barra')).dy),
    );

    final w2d1Card = find.byKey(const ValueKey('routine_session_2_1'));
    final w2d1Edit0 = find
        .descendant(of: w2d1Card, matching: find.byTooltip('Editar ejercicio'))
        .at(0);
    final w2d1Remove1 = find
        .descendant(of: w2d1Card, matching: find.byTooltip('Quitar ejercicio'))
        .at(1);

    await tester.ensureVisible(w2d1Edit0);
    await tester.tap(w2d1Edit0);
    await tester.pump();
    await tester.ensureVisible(w2d1Remove1);
    await tester.tap(w2d1Remove1);
    await tester.pump();

    expect(editedIndices, [3, 1, 4]);
    expect(removedIndices, [2, 1, 0]);
  });

  testWidgets('falls back safely when selected week is removed',
      (tester) async {
    final week1Exercise = _exercise(
      weekNumber: 1,
      dayNumber: 1,
      day: 'LUNES - W1',
      sortOrder: 1,
      name: 'Press banca W1',
    );
    final week2Exercise = _exercise(
      weekNumber: 2,
      dayNumber: 1,
      day: 'LUNES - W2',
      sortOrder: 1,
      name: 'Press inclinado W2',
    );

    final exercisesNotifier = ValueNotifier<List<Map<String, dynamic>>>([
      week1Exercise,
      week2Exercise,
    ]);
    addTearDown(exercisesNotifier.dispose);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ValueListenableBuilder<List<Map<String, dynamic>>>(
            valueListenable: exercisesNotifier,
            builder: (context, exercises, _) => ListView(
              padding: const EdgeInsets.all(16),
              children: [RoutineTable(exercises: exercises)],
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.widgetWithText(ChoiceChip, 'Semana 2'));
    await tester.pump();
    expect(find.text('Rutina activa · Semana 2'), findsOneWidget);
    expect(find.text('Press inclinado W2'), findsOneWidget);

    exercisesNotifier.value = [week1Exercise];
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('Rutina activa · Semana 1'), findsOneWidget);
    expect(find.byType(ChoiceChip), findsNothing);
    expect(find.text('Press banca W1'), findsOneWidget);
    expect(find.text('Press inclinado W2'), findsNothing);
  });

  test('availableWeeksOf returns unique sorted weeks defaulting null to 1', () {
    final weeks = RoutineTable.availableWeeksOf(const [
      {'week_number': 3},
      {'week_number': 1},
      {'week_number': null},
      {'week_number': 3},
      {'week_number': 2},
    ]);
    expect(weeks, [1, 2, 3]);
    expect(RoutineTable.availableWeeksOf(const []), isEmpty);
  });

  testWidgets(
      'respects manually collapsed sessions across rebuilds and opens next session when open session is deleted',
      (tester) async {
    final d1 = _exercise(
      weekNumber: 1,
      dayNumber: 1,
      day: 'DÍA UNO',
      sortOrder: 1,
      name: 'Press banca',
    );
    final d2 = _exercise(
      weekNumber: 1,
      dayNumber: 2,
      day: 'DÍA DOS',
      sortOrder: 1,
      name: 'Sentadilla',
    );

    final notifier = ValueNotifier<List<Map<String, dynamic>>>([d1, d2]);
    addTearDown(notifier.dispose);

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ValueListenableBuilder<List<Map<String, dynamic>>>(
            valueListenable: notifier,
            builder: (context, exercises, _) => ListView(
              padding: const EdgeInsets.all(16),
              children: [RoutineTable(exercises: exercises)],
            ),
          ),
        ),
      ),
    );

    // Manually collapse Day 1 so all sessions are collapsed
    await tester.tap(find.text('Día 1 · DÍA UNO'));
    await tester.pump();
    expect(find.text('Press banca'), findsNothing);
    expect(find.text('Sentadilla'), findsNothing);

    // Rebuild with updated Day 2 name; manual collapse must be preserved
    notifier.value = [
      d1,
      _exercise(
        weekNumber: 1,
        dayNumber: 2,
        day: 'DÍA DOS',
        sortOrder: 1,
        name: 'Sentadilla frontal',
      ),
    ];
    await tester.pump();
    expect(find.text('Press banca'), findsNothing);
    expect(find.text('Sentadilla frontal'), findsNothing);

    // Expand Day 1 again, then remove Day 1 -> Day 2 should open automatically
    await tester.tap(find.text('Día 1 · DÍA UNO'));
    await tester.pump();
    expect(find.text('Press banca'), findsOneWidget);

    notifier.value = [
      _exercise(
        weekNumber: 1,
        dayNumber: 2,
        day: 'DÍA DOS',
        sortOrder: 1,
        name: 'Sentadilla frontal',
      ),
    ];
    await tester.pump();
    expect(find.text('Sentadilla frontal'), findsOneWidget);
  });

  testWidgets(
      'AthleteDetailScreen avoids duplicate header and seeds new exercise with selected week',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final apiClient = _AthleteDetailApiClient([
      _exercise(
        weekNumber: 1,
        dayNumber: 1,
        day: 'LUNES W1',
        sortOrder: 1,
        name: 'Press banca W1',
      ),
      _exercise(
        weekNumber: 2,
        dayNumber: 3,
        day: 'MIÉRCOLES W2',
        sortOrder: 1,
        name: 'Peso muerto W2',
      ),
    ]);

    await tester.pumpWidget(
      Provider<ApiClient>.value(
        value: apiClient,
        child: const MaterialApp(
          home: AthleteDetailScreen(
            athleteId: 'athlete-1',
            relationshipId: 'rel-1',
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Rutina activa · Semana 1'), findsOneWidget);
    expect(find.text('Rutina activa'), findsNothing);

    await tester.tap(find.widgetWithText(ChoiceChip, 'Semana 2'));
    await tester.pump();
    expect(find.text('Rutina activa · Semana 2'), findsOneWidget);

    await tester.tap(find.text('Editar rutina'));
    await tester.pump();
    await tester.tap(find.text('Agregar ejercicio'));
    await tester.pumpAndSettle();

    expect(find.text('Agregar ejercicio'), findsNWidgets(2));
    final weekField = find.widgetWithText(TextFormField, '2');
    expect(weekField, findsOneWidget);
    expect(find.widgetWithText(TextFormField, '3'), findsNWidgets(2));
    expect(find.widgetWithText(TextFormField, 'MIÉRCOLES W2'), findsOneWidget);
  });
}

class _AthleteDetailApiClient extends ApiClient {
  final List<Map<String, dynamic>> exercises;

  _AthleteDetailApiClient(this.exercises);

  @override
  Future<dynamic> get(String url, {Map<String, String>? headers}) async => {
        'athlete': {
          'id': 'athlete-1',
          'first_name': 'Juan',
          'last_name': 'Pérez',
        },
        'records': const <dynamic>[],
        'routine': {
          'id': 'routine-1',
          'exercises': exercises,
        },
      };
}
