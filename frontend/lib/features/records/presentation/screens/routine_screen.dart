import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/constants/api_endpoints.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/widgets/routine_exercise_editor.dart';
import '../../../../core/widgets/routine_table.dart';

class RoutineScreen extends StatefulWidget {
  const RoutineScreen({super.key});

  @override
  State<RoutineScreen> createState() => _RoutineScreenState();
}

class _RoutineScreenState extends State<RoutineScreen> {
  Map<String, dynamic>? _routine;
  String? _error;
  bool _loading = true;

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

  Future<void> _editExerciseSets(int index) async {
    final versionId = _routine?['id'];
    final exercises = (_routine?['exercises'] as List<dynamic>? ?? const [])
        .map((item) => Map<String, dynamic>.from(item as Map))
        .toList();
    if (versionId == null || index < 0 || index >= exercises.length) return;
    final exercise = exercises[index];
    final exerciseId = exercise['id'];
    if (exerciseId == null) return;

    final saved = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => RoutineExerciseEditor(
        exercise: exercise,
        setsOnly: true,
        onApply: (edited) async {
          await context.read<ApiClient>().put(
            ApiEndpoints.activeRoutineSets,
            body: {
              'expected_version_id': versionId,
              'exercises': [
                {
                  'exercise_id': exerciseId,
                  'set_details': edited['set_details'],
                },
              ],
            },
          );
        },
      ),
    );
    if (saved == null || !mounted) return;
    await _load();
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text(
          'Series actualizadas en tu rutina.',
          style: TextStyle(
            color: AppColors.onSecondary,
            fontWeight: FontWeight.w600,
          ),
        ),
        backgroundColor: AppColors.success,
      ),
    );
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
            onPressed: _loading ? null : _load,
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
                          onEdit: canEditSets ? _editExerciseSets : null,
                          onRemove: null,
                          editTooltip: 'Editar series',
                        ),
                      ],
                    ),
    );
  }
}
