import 'package:flutter_test/flutter_test.dart';
import 'package:forgialab_app/features/records/data/models/personal_record_model.dart';

void main() {
  test('personal record preserves its optional routine exercise reference', () {
    final model = PersonalRecordModel.fromJson({
      'id': 'pr-1',
      'exercise_name': 'Sentadilla Trasera',
      'routine_exercise_id': 'routine-exercise-1',
      'weight_kg': 120,
      'reps': 5,
      'record_date': '2026-12-01',
    });

    expect(model.routineExerciseId, 'routine-exercise-1');
    expect(model.toJson()['routine_exercise_id'], 'routine-exercise-1');
  });
}
