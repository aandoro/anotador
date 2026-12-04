import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:forgialab_app/core/constants/api_endpoints.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/core/widgets/routine_exercise_editor.dart';
import 'package:forgialab_app/core/widgets/routine_table.dart';
import 'package:forgialab_app/features/records/data/datasources/exercise_remote_datasource.dart';
import 'package:forgialab_app/features/records/domain/entities/exercise.dart';
import 'package:forgialab_app/features/records/presentation/providers/records_provider.dart';
import 'package:forgialab_app/features/records/presentation/screens/routine_screen.dart';
import 'package:forgialab_app/features/trainer/presentation/screens/trainer_athletes_screen.dart';
import 'package:provider/provider.dart';

class _UnusedExerciseDataSource implements ExerciseRemoteDataSource {
  @override
  Future<List<Exercise>> searchExercises(String query) async => const [];
}

class _TrackingRecordsProvider extends RecordsProvider {
  int loadCount = 0;

  _TrackingRecordsProvider()
      : super(exerciseDataSource: _UnusedExerciseDataSource());

  @override
  Future<void> loadRecords() async {
    loadCount += 1;
  }
}

class _RoutineApiClient extends ApiClient {
  int getCount = 0;
  String? lastPutUrl;
  Map<String, dynamic>? lastPutBody;
  ApiException? putError;
  Map<String, dynamic> routine = {
    'id': 'version-1',
    'version_number': 2,
    'exercises': [
      {
        'id': 'ex-1',
        'week_number': 1,
        'day_number': 1,
        'day': 'LUNES - PUSH',
        'sort_order': 1,
        'exercise_name': 'Press banca con barra',
        'rest_seconds': 120,
        'warmup_notes': 'Movilidad',
        'notes': 'Pausa en el pecho',
        'is_completed': false,
        'completed_at': null,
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

  @override
  Future<dynamic> get(String url, {Map<String, String>? headers}) async {
    getCount += 1;
    return routine;
  }

  @override
  Future<dynamic> put(
    String url, {
    Map<String, dynamic>? body,
    Map<String, String>? headers,
  }) async {
    lastPutUrl = url;
    lastPutBody = body;
    if (putError != null) throw putError!;
    final updates = (body?['exercises'] as List<dynamic>? ?? const [])
        .cast<Map<String, dynamic>>();
    final update = updates.first;
    final existingExercises = (routine['exercises'] as List<dynamic>)
        .map((item) => Map<String, dynamic>.from(item as Map))
        .toList();
    final current = existingExercises[0];
    final nextCompleted = update.containsKey('completed')
        ? update['completed'] == true
        : (current['is_completed'] == true);
    existingExercises[0] = {
      ...current,
      'id': 'ex-1-v3',
      if (update.containsKey('set_details'))
        'set_details': update['set_details'] as List<dynamic>,
      'is_completed': nextCompleted,
      'completed_at': nextCompleted ? '2026-12-04T18:00:00Z' : null,
    };
    routine = {
      ...routine,
      'id': 'version-2',
      'version_number': 3,
      'exercises': existingExercises,
    };
    return {'version_number': 3, 'updated_rows': updates.length, 'recorded_prs': nextCompleted ? 1 : 0};
  }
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
  testWidgets('shows a tabular routine with set columns without rest or warmup columns',
      (tester) async {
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
    expect(find.text('Descanso'), findsNothing);
    expect(find.text('Entrada en calor'), findsNothing);
    expect(find.byType(ChoiceChip), findsNothing);
    expect(find.text('Serie 1'), findsOneWidget);
    expect(find.text('Serie 2'), findsOneWidget);
    expect(find.text('Press banca con barra'), findsOneWidget);
    expect(find.text('75 · 8 · 7'), findsOneWidget);
    expect(find.text('77.5 · 8 · 8'), findsOneWidget);
    expect(find.byTooltip('Editar series'), findsOneWidget);

    final table = tester.widget<DataTable>(find.byType(DataTable));
    // Estado, Orden, Ejercicio, Serie 1..N, Notas, Acciones => 5 + N
    expect(table.columns, hasLength(7));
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

    final table = tester.widget<DataTable>(find.byType(DataTable));
    // Estado, Orden, Ejercicio, Serie 1, Notas, Acciones => 5 + 1
    expect(table.columns, hasLength(6));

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
    expect(find.text('Descanso'), findsNothing);
    expect(find.text('Entrada en calor'), findsNothing);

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
    // Estado, Orden, Ejercicio, Serie 1..N, Notas => 4 + N
    expect(tables[0].columns, hasLength(6));
    expect(tables[1].columns, hasLength(8));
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

  testWidgets(
      'RoutineExerciseEditor omits rest and warmup inputs, preserves metadata and does not overflow on mobile',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(360, 740));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    Map<String, dynamic>? result;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: ElevatedButton(
              onPressed: () async {
                result = await showDialog<Map<String, dynamic>>(
                  context: context,
                  builder: (_) => const RoutineExerciseEditor(
                    exercise: {
                      'week_number': 1,
                      'day_number': 2,
                      'day': 'MARTES - PULL',
                      'sort_order': 3,
                      'exercise_name': 'Remo con barra',
                      'rest_seconds': 120,
                      'warmup_notes': 'Movilidad torácica',
                      'notes': 'Espalda neutra',
                      'set_details': [
                        {
                          'set_number': 1,
                          'weight_kg': 70,
                          'repetitions': 10,
                          'rir_rpe': 8,
                        },
                      ],
                    },
                  ),
                );
              },
              child: const Text('Abrir'),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Abrir'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('Editar ejercicio'), findsOneWidget);
    expect(find.text('Descanso entre series (min)'), findsNothing);
    expect(find.text('Entrada en calor'), findsNothing);

    final notesField = find.widgetWithText(TextFormField, 'Espalda neutra');
    await tester.enterText(notesField, 'Controlar fase excéntrica');
    await tester.tap(find.text('Aplicar'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(result, isNotNull);
    expect(result!['rest_seconds'], 120);
    expect(result!['warmup_notes'], 'Movilidad torácica');
    expect(result!['notes'], 'Controlar fase excéntrica');
    expect(result!['exercise_name'], 'Remo con barra');
  });

  testWidgets(
      'RoutineExerciseEditor setsOnly shows read-only summary and target guide without add/remove sets on mobile',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(360, 740));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    Map<String, dynamic>? result;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: ElevatedButton(
              onPressed: () async {
                result = await showDialog<Map<String, dynamic>>(
                  context: context,
                  builder: (_) => const RoutineExerciseEditor(
                    setsOnly: true,
                    exercise: {
                      'week_number': 2,
                      'day_number': 1,
                      'day': 'LUNES - PUSH',
                      'sort_order': 3,
                      'exercise_name': 'Sentadilla trasera',
                      'rest_seconds': 150,
                      'warmup_notes': 'Movilidad',
                      'notes': 'Controlar bajada',
                      'set_details': [
                        {
                          'set_number': 1,
                          'weight_kg': 90,
                          'repetitions': 6,
                          'rir_rpe': 7,
                        },
                        {
                          'set_number': 2,
                          'weight_kg': 95,
                          'repetitions': 6,
                          'rir_rpe': 8,
                        },
                      ],
                    },
                  ),
                );
              },
              child: const Text('Abrir setsOnly'),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Abrir setsOnly'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('Editar series'), findsOneWidget);
    expect(find.text('Sentadilla trasera'), findsOneWidget);
    expect(
      find.text('Semana 2 · Día 1 · LUNES - PUSH · Orden 3'),
      findsOneWidget,
    );
    expect(find.text('Notas: Controlar bajada'), findsOneWidget);
    expect(find.text('Objetivo: 90 kg · 6 reps · RPE 7'), findsOneWidget);
    expect(find.text('Objetivo: 95 kg · 6 reps · RPE 8'), findsOneWidget);
    expect(find.text('Agregar serie'), findsNothing);
    expect(find.byTooltip('Quitar serie'), findsNothing);
    expect(find.widgetWithText(TextFormField, 'Sentadilla trasera'), findsNothing);
    expect(find.widgetWithText(TextFormField, 'LUNES - PUSH'), findsNothing);
    // Only 2 sets * 3 fields = 6 TextFormFields
    expect(find.byType(TextFormField), findsNWidgets(6));

    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), '92.5');
    await tester.enterText(fields.at(4), '5');
    await tester.enterText(fields.at(5), '9');

    await tester.tap(find.text('Aplicar'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(result, isNotNull);
    expect(result!['set_details'], [
      {
        'set_number': 1,
        'weight_kg': 92.5,
        'repetitions': 6,
        'rir_rpe': 7.0,
      },
      {
        'set_number': 2,
        'weight_kg': 95.0,
        'repetitions': 5,
        'rir_rpe': 9.0,
      },
    ]);
  });

  testWidgets(
      'RoutineScreen allows athlete to edit sets directly, calls PUT activeRoutineSets and reloads table without refreshing RecordsProvider when pending',
      (tester) async {
    final apiClient = _RoutineApiClient();
    final recordsProvider = _TrackingRecordsProvider();
    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: apiClient),
          ChangeNotifierProvider<RecordsProvider>.value(value: recordsProvider),
        ],
        child: const MaterialApp(home: RoutineScreen()),
      ),
    );
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.byTooltip('Editar series'));
    await tester.tap(find.byTooltip('Editar series'));
    await tester.pumpAndSettle();

    expect(find.text('Editar series'), findsOneWidget);
    expect(find.text('Guardar'), findsOneWidget);
    expect(find.text('Agregar serie'), findsNothing);

    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), '82.5');
    await tester.enterText(fields.at(3), '85');
    await tester.enterText(fields.at(4), '6');
    await tester.enterText(fields.at(5), '9');

    await tester.tap(find.text('Guardar'));
    await tester.pumpAndSettle();

    expect(apiClient.lastPutUrl, ApiEndpoints.activeRoutineSets);
    expect(apiClient.lastPutBody, {
      'expected_version_id': 'version-1',
      'exercises': [
        {
          'exercise_id': 'ex-1',
          'set_details': [
            {
              'set_number': 1,
              'weight_kg': 82.5,
              'repetitions': 8,
              'rir_rpe': 7.0,
            },
            {
              'set_number': 2,
              'weight_kg': 85.0,
              'repetitions': 6,
              'rir_rpe': 9.0,
            },
          ],
        },
      ],
    });
    expect(apiClient.getCount, 2);
    expect(recordsProvider.loadCount, 0);
    expect(find.text('82.5 · 8 · 7'), findsOneWidget);
    expect(find.text('85 · 6 · 9'), findsOneWidget);
    expect(find.text('Series actualizadas en tu rutina.'), findsOneWidget);
  });

  testWidgets(
      'RoutineScreen keeps editor open, shows error message and preserves typed values on 409 conflict',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(360, 740));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    const conflictMessage =
        'La rutina cambió desde que la abriste. Actualiza la pantalla antes de guardar.';
    final apiClient = _RoutineApiClient()
      ..putError = ApiException(conflictMessage, statusCode: 409);

    await tester.pumpWidget(
      Provider<ApiClient>.value(
        value: apiClient,
        child: const MaterialApp(home: RoutineScreen()),
      ),
    );
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.byTooltip('Editar series'));
    await tester.tap(find.byTooltip('Editar series'));
    await tester.pumpAndSettle();

    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), '99');
    await tester.enterText(fields.at(3), '105');
    await tester.enterText(fields.at(4), '4');

    await tester.tap(find.text('Guardar'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.byType(AlertDialog), findsOneWidget);
    expect(find.text('Editar series'), findsOneWidget);
    expect(find.text(conflictMessage), findsOneWidget);
    expect(find.widgetWithText(TextFormField, '99'), findsOneWidget);
    expect(find.widgetWithText(TextFormField, '105'), findsOneWidget);
    expect(find.widgetWithText(TextFormField, '4'), findsOneWidget);
    expect(apiClient.getCount, 1);
  });

  testWidgets(
      'RoutineExerciseEditor coach mode supports rep ranges, optional KG/RPE and validates inverted ranges and RPE 1..10',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(600, 900));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    Map<String, dynamic>? result;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: ElevatedButton(
              onPressed: () async {
                result = await showDialog<Map<String, dynamic>>(
                  context: context,
                  builder: (_) => const RoutineExerciseEditor(
                    exercise: {
                      'id': 'coach-ex-1',
                      'week_number': 1,
                      'day_number': 1,
                      'day': 'LUNES - PUSH',
                      'sort_order': 1,
                      'exercise_name': 'Press inclinado',
                      'set_details': [
                        {
                          'set_number': 1,
                          'weight_kg': null,
                          'repetitions': '8-10',
                          'rir_rpe': null,
                        },
                      ],
                    },
                  ),
                );
              },
              child: const Text('Abrir coach'),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Abrir coach'));
    await tester.pumpAndSettle();

    expect(find.text('KG (opc.)'), findsOneWidget);
    expect(find.text('RPE (opc.)'), findsOneWidget);

    final fields = find.byType(TextFormField);
    // Test invalid inverted range & invalid RPE 0
    await tester.enterText(fields.at(7), '12-8');
    await tester.enterText(fields.at(8), '0');
    await tester.tap(find.text('Aplicar'));
    await tester.pumpAndSettle();
    expect(
      find.text('El rango debe ir de menor a mayor (ej. 8-10).'),
      findsOneWidget,
    );
    expect(find.text('RPE debe estar entre 1 y 10.'), findsOneWidget);
    expect(result, isNull);

    // Test RPE 11 rejected
    await tester.enterText(fields.at(7), '8 - 10');
    await tester.enterText(fields.at(8), '11');
    await tester.tap(find.text('Aplicar'));
    await tester.pumpAndSettle();
    expect(find.text('RPE debe estar entre 1 y 10.'), findsOneWidget);

    // Clear RPE (optional) and keep normalized range
    await tester.enterText(fields.at(8), '');
    await tester.tap(find.text('Aplicar'));
    await tester.pumpAndSettle();

    expect(result, isNotNull);
    expect(result!['id'], 'coach-ex-1');
    expect(result!['set_details'], [
      {
        'set_number': 1,
        'weight_kg': null,
        'repetitions': '8-10',
        'rir_rpe': null,
      },
    ]);
  });

  testWidgets(
      'RoutineExerciseEditor setsOnly clears range reps into hint, requires KG/single reps/RPE 1..10 on mobile',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(360, 740));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    Map<String, dynamic>? result;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: ElevatedButton(
              onPressed: () async {
                result = await showDialog<Map<String, dynamic>>(
                  context: context,
                  builder: (_) => const RoutineExerciseEditor(
                    setsOnly: true,
                    completing: true,
                    exercise: {
                      'week_number': 1,
                      'day_number': 1,
                      'day': 'LUNES',
                      'sort_order': 1,
                      'exercise_name': 'Press con mancuernas',
                      'set_details': [
                        {
                          'set_number': 1,
                          'weight_kg': null,
                          'repetitions': '8-10',
                          'rir_rpe': null,
                        },
                      ],
                    },
                  ),
                );
              },
              child: const Text('Abrir completar'),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Abrir completar'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(find.text('Completar ejercicio'), findsOneWidget);
    expect(find.text('Guardar y completar'), findsOneWidget);
    expect(find.text('Objetivo: 8-10 reps'), findsOneWidget);

    final fields = find.byType(TextFormField);
    expect(tester.widget<TextFormField>(fields.at(1)).controller!.text, isEmpty);

    // Reject empty KG, range reps, and RPE 11
    await tester.enterText(fields.at(1), '8-10');
    await tester.enterText(fields.at(2), '11');
    await tester.tap(find.text('Guardar y completar'));
    await tester.pumpAndSettle();
    expect(find.text('Completa KG.'), findsOneWidget);
    expect(
      find.text('Repeticiones debe ser un entero positivo.'),
      findsOneWidget,
    );
    expect(find.text('RPE debe estar entre 1 y 10.'), findsOneWidget);

    // Valid values pass
    await tester.enterText(fields.at(0), '24');
    await tester.enterText(fields.at(1), '9');
    await tester.enterText(fields.at(2), '8.5');
    await tester.tap(find.text('Guardar y completar'));
    await tester.pumpAndSettle();

    expect(tester.takeException(), isNull);
    expect(result!['set_details'], [
      {
        'set_number': 1,
        'weight_kg': 24.0,
        'repetitions': 9,
        'rir_rpe': 8.5,
      },
    ]);
  });

  testWidgets(
      'RoutineTable shows completion icons before Orden, range format with em-dash, and X/Y completion counter',
      (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: RoutineTable(
            exercises: [
              {
                'week_number': 1,
                'day_number': 1,
                'day': 'LUNES - PUSH',
                'sort_order': 1,
                'exercise_name': 'Press banca',
                'is_completed': true,
                'completed_at': '2026-12-04T10:00:00Z',
                'set_details': [
                  {
                    'set_number': 1,
                    'weight_kg': 80.0,
                    'repetitions': 8,
                    'rir_rpe': 8.0,
                  },
                ],
              },
              {
                'week_number': 1,
                'day_number': 1,
                'day': 'LUNES - PUSH',
                'sort_order': 2,
                'exercise_name': 'Aperturas',
                'is_completed': false,
                'completed_at': null,
                'set_details': [
                  {
                    'set_number': 1,
                    'weight_kg': null,
                    'repetitions': '8-10',
                    'rir_rpe': null,
                  },
                ],
              },
            ],
          ),
        ),
      ),
    );

    expect(find.text('2 ejercicios · 1/2 completados'), findsOneWidget);
    expect(find.text('80 · 8 · 8'), findsOneWidget);
    expect(find.text('— · 8-10'), findsOneWidget);
    expect(find.byIcon(Icons.check_circle), findsOneWidget);
    expect(find.byIcon(Icons.radio_button_unchecked), findsOneWidget);
    expect(
      tester.getTopLeft(find.byIcon(Icons.check_circle)).dx,
      lessThan(tester.getTopLeft(find.text('1')).dx),
    );
  });

  testWidgets(
      'RoutineScreen supports 1-tap complete, modal completion when range/missing fields, unmark, and refreshes RecordsProvider',
      (tester) async {
    final apiClient = _RoutineApiClient();
    final recordsProvider = _TrackingRecordsProvider();

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          Provider<ApiClient>.value(value: apiClient),
          ChangeNotifierProvider<RecordsProvider>.value(value: recordsProvider),
        ],
        child: const MaterialApp(home: RoutineScreen()),
      ),
    );
    await tester.pumpAndSettle();

    // 1. Complete ready exercise in 1 tap
    await tester.tap(find.byTooltip('Marcar como completado'));
    await tester.pumpAndSettle();

    expect(apiClient.lastPutBody, {
      'expected_version_id': 'version-1',
      'exercises': [
        {
          'exercise_id': 'ex-1',
          'completed': true,
        },
      ],
    });
    expect(recordsProvider.loadCount, 1);
    expect(
      find.text('Ejercicio completado y progreso registrado.'),
      findsOneWidget,
    );
    expect(find.byTooltip('Desmarcar ejercicio'), findsOneWidget);

    // 2. Unmark completed exercise in 1 tap
    await tester.tap(find.byTooltip('Desmarcar ejercicio'));
    await tester.pumpAndSettle();

    expect(apiClient.lastPutBody, {
      'expected_version_id': 'version-2',
      'exercises': [
        {
          'exercise_id': 'ex-1-v3',
          'completed': false,
        },
      ],
    });
    expect(recordsProvider.loadCount, 2);
    expect(find.text('Ejercicio desmarcado y PRs removidos.'), findsOneWidget);
    expect(find.byTooltip('Marcar como completado'), findsOneWidget);

    // 3. Tapping check on incomplete/range exercise opens modal in completing mode
    apiClient.routine = {
      'id': 'version-3',
      'version_number': 4,
      'exercises': [
        {
          'id': 'ex-range',
          'week_number': 1,
          'day_number': 1,
          'day': 'LUNES - PUSH',
          'sort_order': 1,
          'exercise_name': 'Press inclinado',
          'is_completed': false,
          'completed_at': null,
          'set_details': [
            {
              'set_number': 1,
              'weight_kg': null,
              'repetitions': '8-10',
              'rir_rpe': null,
            },
          ],
        },
      ],
    };
    await tester.tap(find.byTooltip('Actualizar rutina'));
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('Marcar como completado'));
    await tester.pumpAndSettle();

    expect(find.text('Completar ejercicio'), findsOneWidget);
    expect(find.text('Guardar y completar'), findsOneWidget);

    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), '60');
    await tester.enterText(fields.at(1), '9');
    await tester.enterText(fields.at(2), '8');
    await tester.tap(find.text('Guardar y completar'));
    await tester.pumpAndSettle();

    expect(apiClient.lastPutBody, {
      'expected_version_id': 'version-3',
      'exercises': [
        {
          'exercise_id': 'ex-range',
          'set_details': [
            {
              'set_number': 1,
              'weight_kg': 60.0,
              'repetitions': 9,
              'rir_rpe': 8.0,
            },
          ],
          'completed': true,
        },
      ],
    });
    expect(recordsProvider.loadCount, 3);
    expect(
      find.text('Ejercicio completado y progreso registrado.'),
      findsOneWidget,
    );
  });

  testWidgets(
      'AthleteDetailScreen preserves exercise id on coach save and seeds default reps for new exercise',
      (tester) async {
    await tester.binding.setSurfaceSize(const Size(1200, 1200));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final apiClient = _AthleteDetailApiClient([
      {
        ..._exercise(
          weekNumber: 1,
          dayNumber: 1,
          day: 'LUNES - PUSH',
          sortOrder: 1,
          name: 'Press banca',
        ),
        'id': 'existing-ex-id',
        'is_completed': true,
        'completed_at': '2026-12-04T10:00:00Z',
      },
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

    await tester.tap(find.text('Editar rutina'));
    await tester.pump();
    await tester.tap(find.text('Agregar ejercicio'));
    await tester.pumpAndSettle();

    expect(find.widgetWithText(TextFormField, '8'), findsOneWidget);
    final dialogFields = find.descendant(
      of: find.byType(AlertDialog),
      matching: find.byType(TextFormField),
    );
    await tester.enterText(dialogFields.at(4), 'Fondos');
    await tester.tap(find.text('Aplicar'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Guardar cambios'));
    await tester.pumpAndSettle();
    await tester.tap(
      find.descendant(
        of: find.byType(AlertDialog),
        matching: find.text('Guardar cambios'),
      ),
    );
    await tester.pumpAndSettle();

    final sentExercises =
        (apiClient.lastPutBody!['exercises'] as List<dynamic>)
            .cast<Map<String, dynamic>>();
    expect(sentExercises, hasLength(2));
    expect(sentExercises[0]['id'], 'existing-ex-id');
    expect(sentExercises[1].containsKey('id'), isFalse);
    expect(sentExercises[1]['exercise_name'], 'Fondos');
  });
}

class _AthleteDetailApiClient extends ApiClient {
  final List<Map<String, dynamic>> exercises;
  Map<String, dynamic>? lastPutBody;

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

  @override
  Future<dynamic> put(
    String url, {
    Map<String, dynamic>? body,
    Map<String, String>? headers,
  }) async {
    lastPutBody = body;
    final sent = (body?['exercises'] as List<dynamic>? ?? const [])
        .cast<Map<String, dynamic>>();
    return {'version_number': 2, 'updated_rows': sent.length};
  }
}
