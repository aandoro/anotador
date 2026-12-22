import '../../../records/data/models/personal_record_model.dart';
import '../../../records/domain/entities/personal_record.dart';
import '../../domain/entities/trainer_entities.dart';

int? _toInt(dynamic value) {
  if (value == null) return null;
  if (value is int) return value;
  if (value is num) return value.toInt();
  return int.tryParse(value.toString().trim());
}

double? _toDouble(dynamic value) {
  if (value == null) return null;
  if (value is double) return value;
  if (value is num) return value.toDouble();
  return double.tryParse(value.toString().trim().replaceAll(',', '.'));
}

String? _toNullableString(dynamic value) {
  if (value == null) return null;
  return value.toString();
}

class TrainerRelationshipModel extends TrainerRelationship {
  const TrainerRelationshipModel({
    required super.id,
    required super.firstName,
    required super.lastName,
    super.profileImageUrl,
    super.relationshipId,
    super.unlinkPending,
  });

  factory TrainerRelationshipModel.fromJson(Map<String, dynamic> json) {
    return TrainerRelationshipModel(
      id: _toNullableString(json['id']) ?? '',
      firstName: _toNullableString(json['first_name']) ?? '',
      lastName: _toNullableString(json['last_name']) ?? '',
      profileImageUrl: _toNullableString(json['profile_image_url']),
      relationshipId: _toNullableString(json['relationship_id']),
      unlinkPending: json['unlink_pending'] == true,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'first_name': firstName,
      'last_name': lastName,
      'profile_image_url': profileImageUrl,
      'relationship_id': relationshipId,
      'unlink_pending': unlinkPending,
    };
  }
}

class RoutineSetModel extends RoutineSet {
  const RoutineSetModel({
    required super.setNumber,
    super.weightKg,
    super.repetitions,
    super.rirRpe,
    super.targetWeightKg,
    super.targetRepetitions,
    super.targetRirRpe,
  });

  factory RoutineSetModel.fromJson(
    Map<String, dynamic> json, {
    int fallbackSetNumber = 1,
  }) {
    return RoutineSetModel(
      setNumber: _toInt(json['set_number']) ?? fallbackSetNumber,
      weightKg: _toDouble(json['weight_kg']),
      repetitions: json['repetitions'],
      rirRpe: _toDouble(json['rir_rpe']),
      targetWeightKg: _toDouble(json['target_weight_kg']),
      targetRepetitions: json['target_repetitions'],
      targetRirRpe: _toDouble(json['target_rir_rpe']),
    );
  }

  factory RoutineSetModel.fromEntity(RoutineSet entity) {
    return RoutineSetModel(
      setNumber: entity.setNumber,
      weightKg: entity.weightKg,
      repetitions: entity.repetitions,
      rirRpe: entity.rirRpe,
      targetWeightKg: entity.targetWeightKg,
      targetRepetitions: entity.targetRepetitions,
      targetRirRpe: entity.targetRirRpe,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'set_number': setNumber,
      'weight_kg': weightKg,
      'repetitions': repetitions,
      'rir_rpe': rirRpe,
      if (targetWeightKg != null) 'target_weight_kg': targetWeightKg,
      if (targetRepetitions != null) 'target_repetitions': targetRepetitions,
      if (targetRirRpe != null) 'target_rir_rpe': targetRirRpe,
    };
  }

  Map<String, dynamic> toAthleteUpdateJson() {
    return {
      'set_number': setNumber,
      'weight_kg': weightKg,
      'repetitions': repetitions,
      'rir_rpe': rirRpe,
    };
  }
}

class RoutineExerciseModel extends RoutineExercise {
  const RoutineExerciseModel({
    super.id,
    super.weekNumber,
    super.dayNumber,
    super.day,
    super.sortOrder,
    super.exerciseName,
    super.sets,
    super.repetitions,
    super.weightKg,
    super.rirRpe,
    super.restSeconds,
    super.notes,
    super.warmupNotes,
    super.completedAt,
    super.isCompleted,
    super.lineageId,
    super.position,
    super.setDetails,
  });

  factory RoutineExerciseModel.fromJson(Map<String, dynamic> json) {
    final rawDetails = json['set_details'] as List<dynamic>? ?? const [];
    final details = <RoutineSetModel>[];
    for (var index = 0; index < rawDetails.length; index++) {
      final raw = rawDetails[index];
      if (raw is Map) {
        details.add(
          RoutineSetModel.fromJson(
            Map<String, dynamic>.from(raw),
            fallbackSetNumber: index + 1,
          ),
        );
      }
    }

    final completedAt = _toNullableString(json['completed_at']);
    final isCompleted = json['is_completed'] == true || completedAt != null;
    final hasExplicitSets = json.containsKey('sets') && json['sets'] != null;

    return RoutineExerciseModel(
      id: _toNullableString(json['id']),
      weekNumber: _toInt(json['week_number']) ?? 1,
      dayNumber: _toInt(json['day_number']) ?? 1,
      day: _toNullableString(json['day']) ?? '',
      sortOrder: _toInt(json['sort_order']),
      exerciseName: _toNullableString(json['exercise_name']) ?? '',
      sets: hasExplicitSets ? _toInt(json['sets']) : null,
      repetitions: json['repetitions'],
      weightKg: _toDouble(json['weight_kg']),
      rirRpe: _toDouble(json['rir_rpe']),
      restSeconds: _toInt(json['rest_seconds']),
      notes: _toNullableString(json['notes']),
      warmupNotes: _toNullableString(json['warmup_notes']),
      completedAt: completedAt,
      isCompleted: isCompleted,
      lineageId: _toNullableString(json['lineage_id']),
      position: _toInt(json['position']),
      setDetails: details,
    );
  }

  factory RoutineExerciseModel.fromEntity(RoutineExercise entity) {
    return RoutineExerciseModel(
      id: entity.id,
      weekNumber: entity.weekNumber,
      dayNumber: entity.dayNumber,
      day: entity.day,
      sortOrder: entity.sortOrder,
      exerciseName: entity.exerciseName,
      sets: entity.sets,
      repetitions: entity.repetitions,
      weightKg: entity.weightKg,
      rirRpe: entity.rirRpe,
      restSeconds: entity.restSeconds,
      notes: entity.notes,
      warmupNotes: entity.warmupNotes,
      completedAt: entity.completedAt,
      isCompleted: entity.isCompleted,
      lineageId: entity.lineageId,
      position: entity.position,
      setDetails: entity.setDetails.map(RoutineSetModel.fromEntity).toList(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      if (id != null) 'id': id,
      if (lineageId != null) 'lineage_id': lineageId,
      if (completedAt != null) 'completed_at': completedAt,
      if (isCompleted) 'is_completed': true,
      'week_number': weekNumber,
      'day_number': dayNumber,
      'day': day,
      'sort_order': effectiveSortOrder,
      'exercise_name': exerciseName,
      'rest_seconds': restSeconds,
      'warmup_notes': warmupNotes,
      'notes': notes,
      'set_details': setDetails
          .map((set) => RoutineSetModel.fromEntity(set).toJson())
          .toList(),
    };
  }

  Map<String, dynamic> toCoachUpdateJson() {
    return {
      if (id != null) 'id': id,
      'week_number': weekNumber,
      'day_number': dayNumber,
      'day': day,
      'warmup_notes': warmupNotes,
      'sort_order': effectiveSortOrder,
      'exercise_name': exerciseName,
      'rest_seconds': restSeconds,
      'notes': notes,
      'set_details': setDetails
          .map((set) => RoutineSetModel.fromEntity(set).toAthleteUpdateJson())
          .toList(),
    };
  }
}

class RoutineVersionModel extends RoutineVersion {
  const RoutineVersionModel({
    super.id,
    super.athleteId,
    super.versionNumber,
    super.isActive,
    super.exercises,
  });

  factory RoutineVersionModel.fromJson(Map<String, dynamic> json) {
    final rawExercises = json['exercises'] as List<dynamic>? ?? const [];
    final exercises = rawExercises
        .whereType<Map>()
        .map(
          (item) => RoutineExerciseModel.fromJson(
            Map<String, dynamic>.from(item),
          ),
        )
        .toList();
    return RoutineVersionModel(
      id: _toNullableString(json['id']),
      athleteId: _toNullableString(json['athlete_id']),
      versionNumber: _toInt(json['version_number']),
      isActive: json['is_active'] is bool ? json['is_active'] as bool : true,
      exercises: exercises,
    );
  }
}

class RoutineSaveResultModel extends RoutineSaveResult {
  const RoutineSaveResultModel({
    required super.versionNumber,
    required super.updatedRows,
    super.recordedPrs,
  });

  factory RoutineSaveResultModel.fromJson(Map<String, dynamic> json) {
    return RoutineSaveResultModel(
      versionNumber: _toInt(json['version_number']) ?? 0,
      updatedRows: _toInt(json['updated_rows']) ?? 0,
      recordedPrs: _toInt(json['recorded_prs']) ?? 0,
    );
  }
}

class RoutineImportResultModel extends RoutineImportResult {
  const RoutineImportResultModel({
    required super.versionNumber,
    required super.importedRows,
  });

  factory RoutineImportResultModel.fromJson(Map<String, dynamic> json) {
    return RoutineImportResultModel(
      versionNumber: _toInt(json['version_number']) ?? 0,
      importedRows: _toInt(json['imported_rows']) ?? 0,
    );
  }
}

class AthleteDetailModel extends AthleteDetail {
  const AthleteDetailModel({
    required super.athlete,
    super.records,
    super.routine,
  });

  factory AthleteDetailModel.fromJson(Map<String, dynamic> json) {
    final rawAthlete = json['athlete'];
    final athlete = rawAthlete is Map
        ? TrainerRelationshipModel.fromJson(
            Map<String, dynamic>.from(rawAthlete),
          )
        : const TrainerRelationshipModel(id: '', firstName: '', lastName: '');
    final rawRecords = json['records'] as List<dynamic>? ?? const [];
    final records = <PersonalRecord>[
      for (final item in rawRecords)
        if (item is Map)
          PersonalRecordModel.fromJson(Map<String, dynamic>.from(item)),
    ];
    final rawRoutine = json['routine'];
    final routine = rawRoutine is Map
        ? RoutineVersionModel.fromJson(Map<String, dynamic>.from(rawRoutine))
        : null;
    return AthleteDetailModel(
      athlete: athlete,
      records: records,
      routine: routine,
    );
  }
}
