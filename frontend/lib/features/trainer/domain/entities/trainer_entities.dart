import 'dart:typed_data';

import '../../../records/domain/entities/personal_record.dart';

class TrainerRelationship {
  final String id;
  final String firstName;
  final String lastName;
  final String? profileImageUrl;
  final String? relationshipId;
  final bool unlinkPending;

  const TrainerRelationship({
    required this.id,
    required this.firstName,
    required this.lastName,
    this.profileImageUrl,
    this.relationshipId,
    this.unlinkPending = false,
  });

  String get fullName => '$firstName $lastName'.trim();
}

class RoutineSet {
  final int setNumber;
  final double? weightKg;
  final Object? repetitions;
  final double? rirRpe;
  final double? targetWeightKg;
  final Object? targetRepetitions;
  final double? targetRirRpe;

  const RoutineSet({
    required this.setNumber,
    this.weightKg,
    this.repetitions,
    this.rirRpe,
    this.targetWeightKg,
    this.targetRepetitions,
    this.targetRirRpe,
  });

  bool get isCompleteForAthlete {
    final weight = weightKg;
    if (weight == null || !weight.isFinite || weight < 0) return false;

    final reps = repetitions;
    if (reps is int) {
      if (reps < 1) return false;
    } else if (reps is num) {
      if (!reps.isFinite || reps != reps.toInt() || reps < 1) return false;
    } else if (reps is String) {
      final trimmed = reps.trim();
      if (!RegExp(r'^\d+$').hasMatch(trimmed)) return false;
      final parsed = int.tryParse(trimmed);
      if (parsed == null || parsed < 1) return false;
    } else {
      return false;
    }

    final rpe = rirRpe;
    if (rpe == null || !rpe.isFinite || rpe < 1 || rpe > 10) return false;
    return true;
  }

  RoutineSet copyWith({
    int? setNumber,
    Object? weightKg = _unset,
    Object? repetitions = _unset,
    Object? rirRpe = _unset,
    Object? targetWeightKg = _unset,
    Object? targetRepetitions = _unset,
    Object? targetRirRpe = _unset,
  }) {
    return RoutineSet(
      setNumber: setNumber ?? this.setNumber,
      weightKg:
          identical(weightKg, _unset) ? this.weightKg : weightKg as double?,
      repetitions:
          identical(repetitions, _unset) ? this.repetitions : repetitions,
      rirRpe: identical(rirRpe, _unset) ? this.rirRpe : rirRpe as double?,
      targetWeightKg: identical(targetWeightKg, _unset)
          ? this.targetWeightKg
          : targetWeightKg as double?,
      targetRepetitions: identical(targetRepetitions, _unset)
          ? this.targetRepetitions
          : targetRepetitions,
      targetRirRpe: identical(targetRirRpe, _unset)
          ? this.targetRirRpe
          : targetRirRpe as double?,
    );
  }
}

class RoutineExercise {
  final String? id;
  final int weekNumber;
  final int dayNumber;
  final String day;
  final int? sortOrder;
  final String exerciseName;
  final int? sets;
  final Object? repetitions;
  final double? weightKg;
  final double? rirRpe;
  final int? restSeconds;
  final String? notes;
  final String? warmupNotes;
  final String? completedAt;
  final bool isCompleted;
  final String? lineageId;
  final int? position;
  final List<RoutineSet> setDetails;

  const RoutineExercise({
    this.id,
    this.weekNumber = 1,
    this.dayNumber = 1,
    this.day = '',
    this.sortOrder,
    this.exerciseName = '',
    this.sets,
    this.repetitions,
    this.weightKg,
    this.rirRpe,
    this.restSeconds,
    this.notes,
    this.warmupNotes,
    this.completedAt,
    this.isCompleted = false,
    this.lineageId,
    this.position,
    this.setDetails = const [],
  });

  int get effectiveSortOrder => sortOrder ?? 1;

  bool get effectivelyCompleted => isCompleted || completedAt != null;

  List<RoutineSet> get effectiveSets {
    if (setDetails.isNotEmpty) return setDetails;
    final count = sets ?? 0;
    if (count < 1) return const [];
    return List<RoutineSet>.generate(
      count,
      (index) => RoutineSet(
        setNumber: index + 1,
        weightKg: weightKg,
        repetitions: repetitions,
        rirRpe: rirRpe,
      ),
    );
  }

  bool get isReadyToComplete {
    final resolved = effectiveSets;
    if (resolved.isEmpty) return false;
    return resolved.every((set) => set.isCompleteForAthlete);
  }

  RoutineExercise copyWith({
    Object? id = _unset,
    int? weekNumber,
    int? dayNumber,
    String? day,
    Object? sortOrder = _unset,
    String? exerciseName,
    Object? sets = _unset,
    Object? repetitions = _unset,
    Object? weightKg = _unset,
    Object? rirRpe = _unset,
    Object? restSeconds = _unset,
    Object? notes = _unset,
    Object? warmupNotes = _unset,
    Object? completedAt = _unset,
    bool? isCompleted,
    Object? lineageId = _unset,
    Object? position = _unset,
    List<RoutineSet>? setDetails,
  }) {
    return RoutineExercise(
      id: identical(id, _unset) ? this.id : id as String?,
      weekNumber: weekNumber ?? this.weekNumber,
      dayNumber: dayNumber ?? this.dayNumber,
      day: day ?? this.day,
      sortOrder:
          identical(sortOrder, _unset) ? this.sortOrder : sortOrder as int?,
      exerciseName: exerciseName ?? this.exerciseName,
      sets: identical(sets, _unset) ? this.sets : sets as int?,
      repetitions:
          identical(repetitions, _unset) ? this.repetitions : repetitions,
      weightKg:
          identical(weightKg, _unset) ? this.weightKg : weightKg as double?,
      rirRpe: identical(rirRpe, _unset) ? this.rirRpe : rirRpe as double?,
      restSeconds: identical(restSeconds, _unset)
          ? this.restSeconds
          : restSeconds as int?,
      notes: identical(notes, _unset) ? this.notes : notes as String?,
      warmupNotes: identical(warmupNotes, _unset)
          ? this.warmupNotes
          : warmupNotes as String?,
      completedAt: identical(completedAt, _unset)
          ? this.completedAt
          : completedAt as String?,
      isCompleted: isCompleted ?? this.isCompleted,
      lineageId:
          identical(lineageId, _unset) ? this.lineageId : lineageId as String?,
      position: identical(position, _unset) ? this.position : position as int?,
      setDetails: setDetails ?? this.setDetails,
    );
  }
}

class RoutineVersion {
  final String? id;
  final String? athleteId;
  final int? versionNumber;
  final bool isActive;
  final List<RoutineExercise> exercises;

  const RoutineVersion({
    this.id,
    this.athleteId,
    this.versionNumber,
    this.isActive = true,
    this.exercises = const [],
  });
}

class RoutineSaveResult {
  final int versionNumber;
  final int updatedRows;
  final int recordedPrs;

  const RoutineSaveResult({
    required this.versionNumber,
    required this.updatedRows,
    this.recordedPrs = 0,
  });
}

class RoutineImportResult {
  final int versionNumber;
  final int importedRows;

  const RoutineImportResult({
    required this.versionNumber,
    required this.importedRows,
  });
}

class RoutineExportFile {
  final Uint8List bytes;
  final String filename;

  const RoutineExportFile({
    required this.bytes,
    required this.filename,
  });
}

class AthleteDetail {
  final TrainerRelationship athlete;
  final List<PersonalRecord> records;
  final RoutineVersion? routine;

  const AthleteDetail({
    required this.athlete,
    this.records = const [],
    this.routine,
  });
}

const Object _unset = Object();
