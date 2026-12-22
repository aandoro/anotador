import 'dart:typed_data';

import '../../../../core/constants/api_endpoints.dart';
import '../../../../core/network/api_client.dart';
import '../../domain/entities/trainer_entities.dart';
import '../models/trainer_models.dart';

abstract class TrainerRemoteDataSource {
  Future<List<TrainerRelationship>> listRelationships();
  Future<void> requestUnlink(String relationshipId);
  Future<AthleteDetail> getAthleteDetail(String athleteId);
  Future<RoutineVersion?> getActiveRoutine();
  Future<RoutineSaveResult> updateAthleteRoutine({
    required String athleteId,
    required String expectedVersionId,
    required List<RoutineExercise> exercises,
  });
  Future<RoutineSaveResult> updateActiveRoutineSets({
    required String expectedVersionId,
    required String exerciseId,
    List<RoutineSet>? setDetails,
    bool? completed,
  });
  Future<RoutineImportResult> importRoutine({
    required String athleteId,
    required List<int> bytes,
    required String filename,
  });
  Future<RoutineExportFile> exportRoutine(String athleteId);
}

class TrainerRemoteDataSourceImpl implements TrainerRemoteDataSource {
  final ApiClient apiClient;

  TrainerRemoteDataSourceImpl({required this.apiClient});

  @override
  Future<List<TrainerRelationship>> listRelationships() async {
    final result =
        await apiClient.get(ApiEndpoints.trainerAthletes) as List<dynamic>;
    return result
        .whereType<Map>()
        .map(
          (item) => TrainerRelationshipModel.fromJson(
            Map<String, dynamic>.from(item),
          ),
        )
        .toList();
  }

  @override
  Future<void> requestUnlink(String relationshipId) async {
    await apiClient.post(ApiEndpoints.trainerUnlink(relationshipId));
  }

  @override
  Future<AthleteDetail> getAthleteDetail(String athleteId) async {
    final result = await apiClient.get(ApiEndpoints.trainerAthlete(athleteId))
        as Map<String, dynamic>;
    return AthleteDetailModel.fromJson(result);
  }

  @override
  Future<RoutineVersion?> getActiveRoutine() async {
    final result = await apiClient.get(ApiEndpoints.activeRoutine);
    if (result == null) return null;
    if (result is Map) {
      return RoutineVersionModel.fromJson(Map<String, dynamic>.from(result));
    }
    throw ApiException('Respuesta inesperada al cargar la rutina activa');
  }

  @override
  Future<RoutineSaveResult> updateAthleteRoutine({
    required String athleteId,
    required String expectedVersionId,
    required List<RoutineExercise> exercises,
  }) async {
    final result = await apiClient.put(
      ApiEndpoints.trainerRoutineUpdate(athleteId),
      body: {
        'expected_version_id': expectedVersionId,
        'exercises': exercises
            .map((exercise) =>
                RoutineExerciseModel.fromEntity(exercise).toCoachUpdateJson())
            .toList(),
      },
    ) as Map<String, dynamic>;
    return RoutineSaveResultModel.fromJson(result);
  }

  @override
  Future<RoutineSaveResult> updateActiveRoutineSets({
    required String expectedVersionId,
    required String exerciseId,
    List<RoutineSet>? setDetails,
    bool? completed,
  }) async {
    final result = await apiClient.put(
      ApiEndpoints.activeRoutineSets,
      body: {
        'expected_version_id': expectedVersionId,
        'exercises': [
          {
            'exercise_id': exerciseId,
            if (setDetails != null)
              'set_details': setDetails
                  .map((set) =>
                      RoutineSetModel.fromEntity(set).toAthleteUpdateJson())
                  .toList(),
            if (completed != null) 'completed': completed,
          },
        ],
      },
    ) as Map<String, dynamic>;
    return RoutineSaveResultModel.fromJson(result);
  }

  @override
  Future<RoutineImportResult> importRoutine({
    required String athleteId,
    required List<int> bytes,
    required String filename,
  }) async {
    final result = await apiClient.postMultipartBytes(
      url: ApiEndpoints.trainerRoutineImport(athleteId),
      bytes: bytes,
      filename: filename,
    ) as Map<String, dynamic>;
    return RoutineImportResultModel.fromJson(result);
  }

  @override
  Future<RoutineExportFile> exportRoutine(String athleteId) async {
    final response =
        await apiClient.getFile(ApiEndpoints.trainerRoutineExport(athleteId));
    final disposition = response.headers['content-disposition'] ?? '';
    final filename = RegExp(r'filename="?([^";]+)"?')
            .firstMatch(disposition)
            ?.group(1) ??
        'rutina_atleta_${DateTime.now().toUtc().toIso8601String().substring(0, 10)}.xlsx';
    return RoutineExportFile(
      bytes: Uint8List.fromList(response.bodyBytes),
      filename: filename,
    );
  }
}
