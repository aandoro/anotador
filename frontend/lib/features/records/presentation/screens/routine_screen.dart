import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/constants/api_endpoints.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/widgets/routine_exercise_editor.dart';
import '../../../../core/widgets/routine_table.dart';
import '../providers/records_provider.dart';

class RoutineScreen extends StatefulWidget {
  const RoutineScreen({super.key});

  @override
  State<RoutineScreen> createState() => _RoutineScreenState();
}

class _RoutineScreenState extends State<RoutineScreen> {
  Map<String, dynamic>? _routine;
  String? _error;
  bool _loading = true;
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final result = await context.read<ApiClient>().get(ApiEndpoints.activeRoutine)
          as Map<String, dynamic>?;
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

  bool _isExerciseReadyToComplete(Map<String, dynamic> exercise) {
    final rawDetails = exercise['set_details'] as List<dynamic>?;
    final List<Map<String, dynamic>> sets;
    if (rawDetails != null && rawDetails.isNotEmpty) {
      sets = rawDetails
          .map((item) => Map<String, dynamic>.from(item as Map))
          .toList();
    } else {
      final count = exercise['sets'] as int? ?? 0;
      if (count < 1) return false;
      sets = List.generate(
        count,
        (_) => {
          'weight_kg': exercise['weight_kg'],
          'repetitions': exercise['repetitions'],
          'rir_rpe': exercise['rir_rpe'],
        },
      );
    }
    if (sets.isEmpty) return false;
    for (final set in sets) {
      final weight = set['weight_kg'];
      if (weight is! num || !weight.isFinite || weight < 0) return false;

      final reps = set['repetitions'];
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

      final rpe = set['rir_rpe'];
      if (rpe is! num || !rpe.isFinite || rpe < 1 || rpe > 10) return false;
    }
    return true;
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
    final versionId = _routine?['id'];
    final exercises = (_routine?['exercises'] as List<dynamic>? ?? const [])
        .map((item) => Map<String, dynamic>.from(item as Map))
        .toList();
    if (versionId == null || index < 0 || index >= exercises.length) return;
    final exercise = exercises[index];
    final exerciseId = exercise['id'];
    if (exerciseId == null) return;
    final wasCompleted =
        exercise['is_completed'] == true || exercise['completed_at'] != null;

    final saved = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => RoutineExerciseEditor(
        exercise: exercise,
        setsOnly: true,
        completing: markCompleted,
        onApply: (edited) async {
          await context.read<ApiClient>().put(
            ApiEndpoints.activeRoutineSets,
            body: {
              'expected_version_id': versionId,
              'exercises': [
                {
                  'exercise_id': exerciseId,
                  'set_details': edited['set_details'],
                  if (markCompleted) 'completed': true,
                },
              ],
            },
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
    final versionId = _routine?['id'];
    final exercises = (_routine?['exercises'] as List<dynamic>? ?? const [])
        .map((item) => Map<String, dynamic>.from(item as Map))
        .toList();
    if (versionId == null || index < 0 || index >= exercises.length) return;
    final exercise = exercises[index];
    final exerciseId = exercise['id'];
    if (exerciseId == null) return;
    final isCompleted =
        exercise['is_completed'] == true || exercise['completed_at'] != null;

    if (!isCompleted && !_isExerciseReadyToComplete(exercise)) {
      await _editExerciseSets(index, markCompleted: true);
      return;
    }

    setState(() => _submitting = true);
    try {
      await context.read<ApiClient>().put(
        ApiEndpoints.activeRoutineSets,
        body: {
          'expected_version_id': versionId,
          'exercises': [
            {
              'exercise_id': exerciseId,
              'completed': !isCompleted,
            },
          ],
        },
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
    final exercises = (_routine?['exercises'] as List<dynamic>? ?? const [])
        .map((item) => Map<String, dynamic>.from(item as Map))
        .toList();
    final canEditSets =
        _routine?['id'] != null && exercises.every((e) => e['id'] != null);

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
                        RoutineTable(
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
