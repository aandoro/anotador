import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/core/widgets/routine_exercise_editor.dart';
import 'package:forgialab_app/core/widgets/routine_table.dart';
import 'package:forgialab_app/features/trainer/data/datasources/trainer_remote_datasource.dart';
import 'package:forgialab_app/features/trainer/data/models/trainer_models.dart';
import 'package:forgialab_app/features/trainer/domain/entities/trainer_entities.dart';

void main() {
  group('Trainer & Routine typed models', () {
    test('TrainerRelationshipModel serializa y deserializa correctamente', () {
      final model = TrainerRelationshipModel.fromJson({
        'id': 'ath-1',
        'first_name': 'Ari',
        'last_name': 'López',
        'relationship_id': 'rel-1',
        'unlink_pending': true,
      });

      expect(model.fullName, 'Ari López');
      expect(model.relationshipId, 'rel-1');
      expect(model.unlinkPending, isTrue);
      expect(model.toJson()['first_name'], 'Ari');
      expect(model.toJson()['unlink_pending'], isTrue);
    });

    test('RoutineSet y RoutineExercise evalúan completitud y copyWith', () {
      const completeSet = RoutineSet(
        setNumber: 1,
        weightKg: 80,
        repetitions: 8,
        rirRpe: 8,
      );
      const rangeSet = RoutineSet(
        setNumber: 1,
        weightKg: 80,
        repetitions: '8-10',
        rirRpe: 8,
      );
      expect(completeSet.isCompleteForAthlete, isTrue);
      expect(rangeSet.isCompleteForAthlete, isFalse);

      final exercise = RoutineExerciseModel.fromJson({
        'id': 'ex-1',
        'week_number': 2,
        'day_number': 1,
        'day': 'PUSH',
        'sort_order': 3,
        'exercise_name': 'Press Banca',
        'sets': 2,
        'repetitions': 8,
        'weight_kg': 70,
        'rir_rpe': 7.5,
      });
      expect(exercise.effectiveSets, hasLength(2));
      expect(exercise.isReadyToComplete, isTrue);
      expect(exercise.effectiveSortOrder, 3);

      final cleared = exercise.copyWith(id: null, notes: 'Pausa');
      expect(cleared.id, isNull);
      expect(cleared.notes, 'Pausa');

      final coachJson =
          RoutineExerciseModel.fromEntity(cleared).toCoachUpdateJson();
      expect(coachJson.containsKey('id'), isFalse);
      expect(coachJson['notes'], 'Pausa');
    });

    test('AthleteDetailModel, SaveResult y ImportResult mapean snake_case', () {
      final detail = AthleteDetailModel.fromJson({
        'athlete': {
          'id': 'ath-1',
          'first_name': 'Juan',
          'last_name': 'Pérez',
        },
        'records': [
          {
            'id': 'pr-1',
            'exercise_name': 'Sentadilla',
            'weight_kg': 120,
            'reps': 5,
            'record_date': '2026-12-01',
          },
        ],
        'routine': {
          'id': 'ver-1',
          'athlete_id': 'ath-1',
          'version_number': 4,
          'is_active': true,
          'exercises': [
            {
              'id': 'ex-1',
              'day': 'LUNES',
              'sort_order': 1,
              'exercise_name': 'Sentadilla',
              'set_details': [
                {
                  'set_number': 1,
                  'weight_kg': 100,
                  'repetitions': '5-8',
                  'rir_rpe': 8,
                },
              ],
            },
          ],
        },
      });

      expect(detail.athlete.fullName, 'Juan Pérez');
      expect(detail.records.single.exerciseName, 'Sentadilla');
      expect(detail.routine?.versionNumber, 4);
      expect(detail.routine?.exercises.single.isReadyToComplete, isFalse);

      final save = RoutineSaveResultModel.fromJson({
        'version_number': 5,
        'updated_rows': 3,
        'recorded_prs': 1,
      });
      expect(save.versionNumber, 5);
      expect(save.updatedRows, 3);
      expect(save.recordedPrs, 1);

      final imported = RoutineImportResultModel.fromJson({
        'version_number': 6,
        'imported_rows': 12,
      });
      expect(imported.versionNumber, 6);
      expect(imported.importedRows, 12);
    });
  });

  group('TrainerRemoteDataSourceImpl', () {
    test('serializa llamadas y parsea respuestas tipadas', () async {
      final calls = <String>[];
      Map<String, dynamic>? lastBody;
      final client = MockClient((request) async {
        calls.add('${request.method} ${request.url.path}');
        if (request.body.isNotEmpty) {
          lastBody = json.decode(request.body) as Map<String, dynamic>;
        }
        if (request.url.path.endsWith('/trainers/athletes')) {
          return http.Response(
            json.encode([
              {
                'id': 'ath-1',
                'first_name': 'Ari',
                'last_name': 'Coach',
                'relationship_id': 'rel-1',
                'unlink_pending': false,
              },
            ]),
            200,
            headers: {'content-type': 'application/json'},
          );
        }
        if (request.url.path.endsWith('/trainers/athletes/ath-1')) {
          return http.Response(
            json.encode({
              'athlete': {
                'id': 'ath-1',
                'first_name': 'Ari',
                'last_name': 'Coach',
              },
              'records': [],
              'routine': null,
            }),
            200,
            headers: {'content-type': 'application/json'},
          );
        }
        if (request.url.path.endsWith('/routine/active')) {
          return http.Response('null', 200,
              headers: {'content-type': 'application/json'});
        }
        if (request.url.path.endsWith('/routine/export')) {
          return http.Response.bytes(
            [1, 2, 3],
            200,
            headers: {
              'content-disposition': 'attachment; filename="rutina_ari.xlsx"',
            },
          );
        }
        return http.Response(
          json.encode({
            'version_number': 2,
            'updated_rows': 1,
            'recorded_prs': 1,
          }),
          200,
          headers: {'content-type': 'application/json'},
        );
      });

      final ds = TrainerRemoteDataSourceImpl(apiClient: ApiClient(client: client));
      final rels = await ds.listRelationships();
      expect(rels.single.fullName, 'Ari Coach');

      final detail = await ds.getAthleteDetail('ath-1');
      expect(detail.athlete.id, 'ath-1');
      expect(detail.routine, isNull);

      expect(await ds.getActiveRoutine(), isNull);

      final updated = await ds.updateAthleteRoutine(
        athleteId: 'ath-1',
        expectedVersionId: 'ver-1',
        exercises: const [
          RoutineExercise(
            id: 'ex-1',
            weekNumber: 1,
            dayNumber: 1,
            day: 'LUNES',
            sortOrder: 1,
            exerciseName: 'Press',
            setDetails: [
              RoutineSet(setNumber: 1, weightKg: 60, repetitions: '8-10', rirRpe: 8),
            ],
          ),
        ],
      );
      expect(updated.versionNumber, 2);
      expect(lastBody?['expected_version_id'], 'ver-1');

      final setsSaved = await ds.updateActiveRoutineSets(
        expectedVersionId: 'ver-1',
        exerciseId: 'ex-1',
        completed: true,
        setDetails: const [
          RoutineSet(setNumber: 1, weightKg: 65, repetitions: 8, rirRpe: 8.5),
        ],
      );
      expect(setsSaved.recordedPrs, 1);

      final exported = await ds.exportRoutine('ath-1');
      expect(exported.filename, 'rutina_ari.xlsx');
      expect(exported.bytes, [1, 2, 3]);
      expect(calls, hasLength(6));
    });
  });

  group('Widgets tipados RoutineTable.typed y RoutineExerciseEditor.typed', () {
    testWidgets('RoutineTable.typed renderiza ejercicios y callbacks', (tester) async {
      int? editedIndex;
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: RoutineTable.typed(
              exercises: const [
                RoutineExercise(
                  id: 'ex-1',
                  weekNumber: 1,
                  dayNumber: 1,
                  day: 'PUSH',
                  sortOrder: 1,
                  exerciseName: 'Press Militar',
                  isCompleted: true,
                  setDetails: [
                    RoutineSet(setNumber: 1, weightKg: 50, repetitions: 8, rirRpe: 8),
                  ],
                ),
              ],
              onEdit: (index) => editedIndex = index,
            ),
          ),
        ),
      );

      expect(find.text('Press Militar'), findsOneWidget);
      await tester.tap(find.byTooltip('Editar ejercicio'));
      expect(editedIndex, 0);
    });

    testWidgets('RoutineExerciseEditor.typed retorna RoutineExercise', (tester) async {
      RoutineExercise? result;
      await tester.pumpWidget(
        MaterialApp(
          home: Builder(
            builder: (context) => Scaffold(
              body: ElevatedButton(
                onPressed: () async {
                  result = await showDialog<RoutineExercise>(
                    context: context,
                    builder: (_) => const RoutineExerciseEditor.typed(
                      exercise: RoutineExercise(
                        id: 'ex-9',
                        weekNumber: 1,
                        dayNumber: 1,
                        day: 'LEGS',
                        sortOrder: 2,
                        exerciseName: 'Sentadilla',
                        setDetails: [
                          RoutineSet(setNumber: 1, weightKg: 100, repetitions: 5, rirRpe: 8),
                        ],
                      ),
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
      await tester.tap(find.text('Aplicar'));
      await tester.pumpAndSettle();

      expect(result, isNotNull);
      expect(result!.id, 'ex-9');
      expect(result!.exerciseName, 'Sentadilla');
      expect(result!.setDetails.single.weightKg, 100);
    });
  });
}
