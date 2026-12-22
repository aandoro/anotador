import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/constants/app_colors.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/widgets/routine_exercise_editor.dart';
import '../../../../core/widgets/routine_table.dart';
import '../../../trainer/data/datasources/trainer_remote_datasource.dart';
import '../../../trainer/domain/entities/trainer_entities.dart';
import '../providers/records_provider.dart';

class RoutineScreen extends StatefulWidget {
  final TrainerRemoteDataSource? dataSource;

  const RoutineScreen({super.key, this.dataSource});

  @override
  State<RoutineScreen> createState() => _RoutineScreenState();
}

class _RoutineScreenState extends State<RoutineScreen> {
  RoutineVersion? _routine;
  String? _error;
  bool _loading = true;
  bool _submitting = false;

  TrainerRemoteDataSource _dataSource() =>
      widget.dataSource ??
      TrainerRemoteDataSourceImpl(apiClient: context.read<ApiClient>());

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final result = await _dataSource().getActiveRoutine();
      if (!mounted) return;
      setState(() {
        _routine = result;
        _error = null;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _error = error.toString();
        _loading = false;
      });
    }
  }

  Future<void> _refreshRecordsIfAvailable() async {
    try {
      await context.read<RecordsProvider>().loadRecords();
    } on ProviderNotFoundException {
      // RoutineScreen can be rendered in isolation without RecordsProvider.
    } catch (_) {
      // Secondary refresh failure should not override the routine save result.
    }
  }

  Future<void> _editExerciseSets(
    int index, {
    bool markCompleted = false,
  }) async {
    if (_submitting) return;
    final routine = _routine;
    final versionId = routine?.id;
    final exercises = routine?.exercises ?? const [];
    if (versionId == null || index < 0 || index >= exercises.length) return;
    final exercise = exercises[index];
    final exerciseId = exercise.id;
    if (exerciseId == null) return;
    final wasCompleted = exercise.effectivelyCompleted;

    final saved = await showDialog<RoutineExercise>(
      context: context,
      builder: (_) => RoutineExerciseEditor.typed(
        exercise: exercise,
        setsOnly: true,
        completing: markCompleted,
        onApply: (edited) async {
          await _dataSource().updateActiveRoutineSets(
            expectedVersionId: versionId,
            exerciseId: exerciseId,
            setDetails: edited.setDetails,
            completed: markCompleted ? true : null,
          );
        },
      ),
    );
    if (saved == null || !mounted) return;
    await _load();
    if (markCompleted || wasCompleted) {
      await _refreshRecordsIfAvailable();
    }
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..clearSnackBars()
      ..showSnackBar(
        SnackBar(
          content: Text(
            markCompleted
                ? 'Ejercicio completado y progreso registrado.'
                : 'Series actualizadas en tu rutina.',
            style: const TextStyle(
              color: AppColors.onSecondary,
              fontWeight: FontWeight.w600,
            ),
          ),
          backgroundColor: AppColors.success,
        ),
      );
  }

  Future<void> _toggleExerciseComplete(int index) async {
    if (_submitting) return;
    final routine = _routine;
    final versionId = routine?.id;
    final exercises = routine?.exercises ?? const [];
    if (versionId == null || index < 0 || index >= exercises.length) return;
    final exercise = exercises[index];
    final exerciseId = exercise.id;
    if (exerciseId == null) return;
    final isCompleted = exercise.effectivelyCompleted;

    if (!isCompleted && !exercise.isReadyToComplete) {
      await _editExerciseSets(index, markCompleted: true);
      return;
    }

    setState(() => _submitting = true);
    try {
      await _dataSource().updateActiveRoutineSets(
        expectedVersionId: versionId,
        exerciseId: exerciseId,
        completed: !isCompleted,
      );
      await _load();
      await _refreshRecordsIfAvailable();
      if (!mounted) return;
      ScaffoldMessenger.of(context)
        ..clearSnackBars()
        ..showSnackBar(
          SnackBar(
            content: Text(
              isCompleted
                  ? 'Ejercicio desmarcado y PRs removidos.'
                  : 'Ejercicio completado y progreso registrado.',
              style: const TextStyle(
                color: AppColors.onSecondary,
                fontWeight: FontWeight.w600,
              ),
            ),
            backgroundColor: AppColors.success,
          ),
        );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
        ..clearSnackBars()
        ..showSnackBar(
          SnackBar(
            content: Text('$error'),
            backgroundColor: AppColors.error,
          ),
        );
    } finally {
      if (mounted) {
        setState(() => _submitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final routine = _routine;
    final exercises = routine?.exercises ?? const [];
    final canEditSets =
        routine?.id != null && exercises.every((exercise) => exercise.id != null);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Mi rutina'),
        actions: [
          IconButton(
            onPressed: _loading || _submitting ? null : _load,
            tooltip: 'Actualizar rutina',
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : exercises.isEmpty
                  ? const Center(child: Text('No tienes una rutina activa.'))
                  : ListView(
                      padding: const EdgeInsets.all(16),
                      children: [
                        RoutineTable.typed(
                          exercises: exercises,
                          onEdit: canEditSets
                              ? (index) => _editExerciseSets(index)
                              : null,
                          onToggleComplete:
                              canEditSets ? _toggleExerciseComplete : null,
                          busy: _submitting,
                          onRemove: null,
                          editTooltip: 'Editar series',
                        ),
                      ],
                    ),
    );
  }
}
