import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/constants/api_endpoints.dart';
import '../../../../core/network/api_client.dart';
import '../../../../core/widgets/routine_exercise_editor.dart';
import '../../../../core/widgets/routine_table.dart';
import '../../utils/routine_file_download.dart';

class TrainerAthletesScreen extends StatefulWidget {
  final bool isTrainer;

  const TrainerAthletesScreen({super.key, this.isTrainer = true});

  @override
  State<TrainerAthletesScreen> createState() => _TrainerAthletesScreenState();
}

class _TrainerAthletesScreenState extends State<TrainerAthletesScreen> {
  List<Map<String, dynamic>> _relationships = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final result = await context.read<ApiClient>().get(ApiEndpoints.trainerAthletes)
          as List<dynamic>;
      if (!mounted) return;
      setState(() {
        _relationships = result.cast<Map<String, dynamic>>();
        _loading = false;
        _error = null;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = error.toString();
      });
    }
  }

  Future<void> _requestUnlink(String relationshipId) async {
    try {
      await context.read<ApiClient>().post(ApiEndpoints.trainerUnlink(relationshipId));
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Solicitud enviada; seguirá activa hasta confirmarse.')),
      );
      await _load();
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$error')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.isTrainer ? 'Mis atletas' : 'Mi entrenador')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  if (_error != null)
                    Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                  if (_relationships.isEmpty)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 24),
                      child: Text(widget.isTrainer
                          ? 'Todavía no tienes atletas vinculados.'
                          : 'Todavía no tienes un entrenador vinculado.'),
                    ),
                  ..._relationships.map(_relationshipTile),
                ],
              ),
            ),
    );
  }

  Widget _relationshipTile(Map<String, dynamic> item) {
    final relationshipId = item['relationship_id'] as String?;
    final title = '${item['first_name']} ${item['last_name']}';
    final pending = item['unlink_pending'] == true;
    return Card(
      child: ListTile(
        leading: const CircleAvatar(child: Icon(Icons.person_outline)),
        title: Text(title),
        subtitle: Text(pending
            ? 'Desvinculación pendiente de confirmación'
            : widget.isTrainer
                ? 'Atleta relacionado'
                : 'Entrenador relacionado'),
        onTap: !widget.isTrainer || relationshipId == null
            ? null
            : () => Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => AthleteDetailScreen(
                      athleteId: item['id'] as String,
                      relationshipId: relationshipId,
                    ),
                  ),
                ),
        trailing: pending || relationshipId == null
            ? null
            : IconButton(
                tooltip: 'Solicitar desvinculación',
                onPressed: () => _requestUnlink(relationshipId),
                icon: const Icon(Icons.link_off),
              ),
      ),
    );
  }
}

class AthleteDetailScreen extends StatefulWidget {
  final String athleteId;
  final String relationshipId;

  const AthleteDetailScreen({
    super.key,
    required this.athleteId,
    required this.relationshipId,
  });

  @override
  State<AthleteDetailScreen> createState() => _AthleteDetailScreenState();
}

class _AthleteDetailScreenState extends State<AthleteDetailScreen> {
  Map<String, dynamic>? _detail;
  List<Map<String, dynamic>>? _routineDraft;
  bool _editingRoutine = false;
  int? _selectedRoutineWeek;
  String? _error;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final result = await context.read<ApiClient>().get(
            ApiEndpoints.trainerAthlete(widget.athleteId),
          ) as Map<String, dynamic>;
      if (mounted) {
        setState(() {
          _detail = result;
          _error = null;
        });
      }
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    }
  }

  Future<void> _exportRoutine() async {
    setState(() => _busy = true);
    try {
      final response = await context.read<ApiClient>().getFile(
            ApiEndpoints.trainerRoutineExport(widget.athleteId),
          );
      final disposition = response.headers['content-disposition'] ?? '';
      final filename = RegExp(r'filename="?([^";]+)"?')
              .firstMatch(disposition)
              ?.group(1) ??
          'rutina_atleta_${DateTime.now().toUtc().toIso8601String().substring(0, 10)}.xlsx';
      await saveRoutineFile(Uint8List.fromList(response.bodyBytes), filename);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$error')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  List<Map<String, dynamic>> _copyRoutineExercises(List<dynamic> exercises) {
    return exercises.map((raw) {
      final exercise = Map<String, dynamic>.from(raw as Map<String, dynamic>);
      exercise['set_details'] =
          (exercise['set_details'] as List<dynamic>? ?? const [])
              .map((set) => Map<String, dynamic>.from(set as Map<String, dynamic>))
              .toList();
      return exercise;
    }).toList();
  }

  void _startRoutineEditing(List<dynamic> exercises) {
    setState(() {
      _routineDraft = _copyRoutineExercises(exercises);
      _editingRoutine = true;
    });
  }

  Future<void> _editRoutineExercise(int index) async {
    final original = Map<String, dynamic>.from(_routineDraft![index]);
    final edited = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => RoutineExerciseEditor(
        exercise: original,
      ),
    );
    if (edited == null || !mounted) return;
    setState(() {
      final sameSession =
          original['week_number'] == edited['week_number'] &&
          original['day_number'] == edited['day_number'];
      if (sameSession) {
        _routineDraft![index] = edited;
        for (final exercise in _routineDraft!) {
          if (exercise['week_number'] == original['week_number'] &&
              exercise['day_number'] == original['day_number']) {
            if (original['day'] != edited['day']) {
              exercise['day'] = edited['day'];
            }
          }
        }
      } else {
        String? targetWarmup;
        var hasTargetSession = false;
        for (var i = 0; i < _routineDraft!.length; i++) {
          if (i == index) continue;
          final other = _routineDraft![i];
          if (other['week_number'] == edited['week_number'] &&
              other['day_number'] == edited['day_number']) {
            hasTargetSession = true;
            final warmup = (other['warmup_notes'] as String?)?.trim();
            if (warmup != null && warmup.isNotEmpty) {
              targetWarmup = other['warmup_notes'] as String?;
              break;
            }
          }
        }
        if (hasTargetSession) {
          edited['warmup_notes'] = targetWarmup;
        }
        _routineDraft![index] = edited;
      }
    });
  }

  Future<void> _addRoutineExercise() async {
    final exercises = _routineDraft!;
    final availableWeeks = RoutineTable.availableWeeksOf(exercises);
    final defaultWeek = (_selectedRoutineWeek != null &&
            availableWeeks.contains(_selectedRoutineWeek))
        ? _selectedRoutineWeek!
        : (availableWeeks.isNotEmpty ? availableWeeks.first : 1);
    Map<String, dynamic>? seed;
    for (final exercise in exercises) {
      if ((exercise['week_number'] as int? ?? 1) == defaultWeek) {
        seed = exercise;
        break;
      }
    }
    seed ??= exercises.isEmpty ? null : exercises.first;
    final added = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (_) => RoutineExerciseEditor(
        isNew: true,
        exercise: {
          'week_number': defaultWeek,
          'day_number': seed?['day_number'] ?? 1,
          'day': seed?['day'] ?? 'Sesión nueva',
          'sort_order': exercises.length + 1,
          'set_details': const [<String, dynamic>{'repetitions': 8}],
        },
      ),
    );
    if (added == null || !mounted) return;
    setState(() => _routineDraft!.add(added));
  }

  Future<void> _saveRoutineEdits() async {
    final routine = _detail?['routine'] as Map<String, dynamic>?;
    if (routine == null || _routineDraft == null) return;
    if (_routineDraft!.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('La rutina debe incluir al menos un ejercicio.')),
      );
      return;
    }
    final shouldSave = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Actualizar rutina del atleta'),
        content: const Text(
          'Se guardará una nueva versión activa. La rutina anterior quedará en el historial.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Seguir editando'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Guardar cambios'),
          ),
        ],
      ),
    );
    if (shouldSave != true || !mounted) return;
    setState(() => _busy = true);
    try {
      final exercises = _routineDraft!.map((exercise) {
        return {
          if (exercise['id'] != null) 'id': exercise['id'],
          'week_number': exercise['week_number'],
          'day_number': exercise['day_number'],
          'day': exercise['day'],
          'warmup_notes': exercise['warmup_notes'],
          'sort_order': exercise['sort_order'],
          'exercise_name': exercise['exercise_name'],
          'rest_seconds': exercise['rest_seconds'],
          'notes': exercise['notes'],
          'set_details': exercise['set_details'],
        };
      }).toList();
      final result = await context.read<ApiClient>().put(
            ApiEndpoints.trainerRoutineUpdate(widget.athleteId),
            body: {
              'expected_version_id': routine['id'],
              'exercises': exercises,
            },
          ) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _editingRoutine = false;
        _routineDraft = null;
      });
      await _load();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Rutina v${result['version_number']} guardada '
              '(${result['updated_rows']} ejercicios).',
            ),
          ),
        );
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('No se pudieron guardar los cambios: $error')),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _importRoutine() async {
    final selected = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: const ['xlsx'],
      withData: true,
    );
    if (selected == null || selected.files.isEmpty) return;
    final file = selected.files.single;
    final bytes = file.bytes;
    if (bytes == null) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('No se pudo leer el archivo seleccionado.')),
        );
      }
      return;
    }
    if (bytes.length > 5 * 1024 * 1024) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('El archivo supera el límite de 5 MB.')),
        );
      }
      return;
    }
    final replaceRoutine = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Reemplazar rutina activa'),
        content: const Text(
          'Al importar, esta rutina reemplazará la activa. Las versiones anteriores '
          'quedarán guardadas, pero no serán visibles como rutina vigente.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Reemplazar'),
          ),
        ],
      ),
    );
    if (replaceRoutine != true || !mounted) return;
    setState(() => _busy = true);
    try {
      final result = await context.read<ApiClient>().postMultipartBytes(
            url: ApiEndpoints.trainerRoutineImport(widget.athleteId),
            bytes: bytes,
            filename: file.name,
          ) as Map<String, dynamic>;
      await _load();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Rutina v${result['version_number']} importada (${result['imported_rows']} ejercicios).')),
        );
      }
    } catch (error) {
      if (mounted) {
        await showDialog<void>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('No se pudo importar la rutina'),
            content: SingleChildScrollView(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 480),
                child: SelectableText('$error'),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.of(context).pop(),
                child: const Text('Cerrar'),
              ),
            ],
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final athlete = _detail?['athlete'] as Map<String, dynamic>?;
    final records = (_detail?['records'] as List<dynamic>?) ?? const [];
    final routine = _detail?['routine'] as Map<String, dynamic>?;
    final routineExercises = (routine?['exercises'] as List<dynamic>?) ?? const [];
    final visibleExercises = _editingRoutine
        ? _routineDraft ?? <Map<String, dynamic>>[]
        : _copyRoutineExercises(routineExercises);
    return Scaffold(
      appBar: AppBar(
        title: Text(athlete == null
            ? 'Atleta'
            : '${athlete['first_name']} ${athlete['last_name']}'),
      ),
      body: _detail == null
          ? Center(child: _error == null ? const CircularProgressIndicator() : Text(_error!))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Text('Récords personales', style: Theme.of(context).textTheme.titleLarge),
                if (records.isEmpty) const Text('Este atleta aún no tiene récords.'),
                ...records.map((record) {
                  final item = record as Map<String, dynamic>;
                  return ListTile(
                    title: Text(item['exercise_name'] as String? ?? 'Ejercicio'),
                    subtitle: Text('${item['weight_kg']} kg · ${item['reps']} repeticiones'),
                  );
                }),
                const SizedBox(height: 20),
                if (visibleExercises.isEmpty) ...[
                  Text(
                    'Rutina activa',
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    _editingRoutine
                        ? 'La rutina debe incluir al menos un ejercicio.'
                        : 'No hay rutina activa. Exporta una plantilla para comenzar.',
                  ),
                ] else
                  RoutineTable(
                    exercises: visibleExercises,
                    onEdit: _editingRoutine ? _editRoutineExercise : null,
                    onRemove: _editingRoutine
                        ? (index) => setState(() => _routineDraft!.removeAt(index))
                        : null,
                    onWeekChanged: (week) => _selectedRoutineWeek = week,
                  ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 12,
                  runSpacing: 8,
                  children: [
                    if (routine != null && !_editingRoutine)
                      OutlinedButton.icon(
                        onPressed: _busy
                            ? null
                            : () => _startRoutineEditing(routineExercises),
                        icon: const Icon(Icons.edit_outlined),
                        label: const Text('Editar rutina'),
                      ),
                    if (_editingRoutine) ...[
                      OutlinedButton.icon(
                        onPressed: _busy ? null : _addRoutineExercise,
                        icon: const Icon(Icons.add),
                        label: const Text('Agregar ejercicio'),
                      ),
                      FilledButton.icon(
                        onPressed: _busy ? null : _saveRoutineEdits,
                        icon: const Icon(Icons.save_outlined),
                        label: const Text('Guardar cambios'),
                      ),
                      TextButton(
                        onPressed: _busy
                            ? null
                            : () => setState(() {
                                  _editingRoutine = false;
                                  _routineDraft = null;
                                }),
                        child: const Text('Cancelar edición'),
                      ),
                    ],
                    OutlinedButton.icon(
                      onPressed:
                          _busy || _editingRoutine ? null : _exportRoutine,
                      icon: const Icon(Icons.download_outlined),
                      label: const Text('Exportar XLSX'),
                    ),
                    FilledButton.icon(
                      onPressed:
                          _busy || _editingRoutine ? null : _importRoutine,
                      icon: const Icon(Icons.upload_file),
                      label: const Text('Importar XLSX'),
                    ),
                    if (_busy)
                      const SizedBox.square(
                        dimension: 24,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      ),
                  ],
                ),
              ],
            ),
    );
  }
}
