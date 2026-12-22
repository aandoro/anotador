import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/network/api_client.dart';
import '../../../../core/widgets/routine_exercise_editor.dart';
import '../../../../core/widgets/routine_table.dart';
import '../../data/datasources/trainer_remote_datasource.dart';
import '../../domain/entities/trainer_entities.dart';
import '../../utils/routine_file_download.dart';

class TrainerAthletesScreen extends StatefulWidget {
  final bool isTrainer;
  final TrainerRemoteDataSource? dataSource;

  const TrainerAthletesScreen({
    super.key,
    this.isTrainer = true,
    this.dataSource,
  });

  @override
  State<TrainerAthletesScreen> createState() => _TrainerAthletesScreenState();
}

class _TrainerAthletesScreenState extends State<TrainerAthletesScreen> {
  List<TrainerRelationship> _relationships = [];
  bool _loading = true;
  String? _error;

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
      final result = await _dataSource().listRelationships();
      if (!mounted) return;
      setState(() {
        _relationships = result;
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
      await _dataSource().requestUnlink(relationshipId);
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

  Widget _relationshipTile(TrainerRelationship item) {
    final relationshipId = item.relationshipId;
    final pending = item.unlinkPending;
    return Card(
      child: ListTile(
        leading: const CircleAvatar(child: Icon(Icons.person_outline)),
        title: Text(item.fullName),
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
                      athleteId: item.id,
                      relationshipId: relationshipId,
                      dataSource: widget.dataSource,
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
  final TrainerRemoteDataSource? dataSource;

  const AthleteDetailScreen({
    super.key,
    required this.athleteId,
    required this.relationshipId,
    this.dataSource,
  });

  @override
  State<AthleteDetailScreen> createState() => _AthleteDetailScreenState();
}

class _AthleteDetailScreenState extends State<AthleteDetailScreen> {
  AthleteDetail? _detail;
  List<RoutineExercise>? _routineDraft;
  bool _editingRoutine = false;
  int? _selectedRoutineWeek;
  String? _error;
  bool _busy = false;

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
      final result = await _dataSource().getAthleteDetail(widget.athleteId);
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
      final file = await _dataSource().exportRoutine(widget.athleteId);
      await saveRoutineFile(file.bytes, file.filename);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$error')));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  List<RoutineExercise> _copyRoutineExercises(List<RoutineExercise> exercises) {
    return exercises
        .map(
          (exercise) => exercise.copyWith(
            setDetails: List<RoutineSet>.from(exercise.setDetails),
          ),
        )
        .toList();
  }

  void _startRoutineEditing(List<RoutineExercise> exercises) {
    setState(() {
      _routineDraft = _copyRoutineExercises(exercises);
      _editingRoutine = true;
    });
  }

  Future<void> _editRoutineExercise(int index) async {
    final original = _routineDraft![index];
    final edited = await showDialog<RoutineExercise>(
      context: context,
      builder: (_) => RoutineExerciseEditor.typed(
        exercise: original,
      ),
    );
    if (edited == null || !mounted) return;
    setState(() {
      final sameSession = original.weekNumber == edited.weekNumber &&
          original.dayNumber == edited.dayNumber;
      if (sameSession) {
        _routineDraft![index] = edited;
        if (original.day != edited.day) {
          for (var i = 0; i < _routineDraft!.length; i++) {
            final item = _routineDraft![i];
            if (item.weekNumber == original.weekNumber &&
                item.dayNumber == original.dayNumber) {
              _routineDraft![i] = item.copyWith(day: edited.day);
            }
          }
        }
      } else {
        String? targetWarmup;
        var hasTargetSession = false;
        for (var i = 0; i < _routineDraft!.length; i++) {
          if (i == index) continue;
          final other = _routineDraft![i];
          if (other.weekNumber == edited.weekNumber &&
              other.dayNumber == edited.dayNumber) {
            hasTargetSession = true;
            final warmup = other.warmupNotes?.trim();
            if (warmup != null && warmup.isNotEmpty) {
              targetWarmup = other.warmupNotes;
              break;
            }
          }
        }
        _routineDraft![index] = hasTargetSession
            ? edited.copyWith(warmupNotes: targetWarmup)
            : edited;
      }
    });
  }

  Future<void> _addRoutineExercise() async {
    final exercises = _routineDraft!;
    final availableWeeks = RoutineTable.availableWeeksOfModels(exercises);
    final defaultWeek = (_selectedRoutineWeek != null &&
            availableWeeks.contains(_selectedRoutineWeek))
        ? _selectedRoutineWeek!
        : (availableWeeks.isNotEmpty ? availableWeeks.first : 1);
    RoutineExercise? seed;
    for (final exercise in exercises) {
      if (exercise.weekNumber == defaultWeek) {
        seed = exercise;
        break;
      }
    }
    seed ??= exercises.isEmpty ? null : exercises.first;
    final added = await showDialog<RoutineExercise>(
      context: context,
      builder: (_) => RoutineExerciseEditor.typed(
        isNew: true,
        exercise: RoutineExercise(
          weekNumber: defaultWeek,
          dayNumber: seed?.dayNumber ?? 1,
          day: seed?.day ?? 'Sesión nueva',
          sortOrder: exercises.length + 1,
          setDetails: const [RoutineSet(setNumber: 1, repetitions: 8)],
        ),
      ),
    );
    if (added == null || !mounted) return;
    setState(() => _routineDraft!.add(added));
  }

  Future<void> _saveRoutineEdits() async {
    final routine = _detail?.routine;
    final expectedVersionId = routine?.id;
    if (routine == null || expectedVersionId == null || _routineDraft == null) {
      return;
    }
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
      final result = await _dataSource().updateAthleteRoutine(
        athleteId: widget.athleteId,
        expectedVersionId: expectedVersionId,
        exercises: _routineDraft!,
      );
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
              'Rutina v${result.versionNumber} guardada '
              '(${result.updatedRows} ejercicios).',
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
      final result = await _dataSource().importRoutine(
        athleteId: widget.athleteId,
        bytes: bytes,
        filename: file.name,
      );
      await _load();
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Rutina v${result.versionNumber} importada (${result.importedRows} ejercicios).',
            ),
          ),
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
    final detail = _detail;
    final athlete = detail?.athlete;
    final records = detail?.records ?? const [];
    final routine = detail?.routine;
    final routineExercises = routine?.exercises ?? const [];
    final visibleExercises = _editingRoutine
        ? (_routineDraft ?? const <RoutineExercise>[])
        : routineExercises;
    return Scaffold(
      appBar: AppBar(
        title: Text(athlete == null ? 'Atleta' : athlete.fullName),
      ),
      body: detail == null
          ? Center(child: _error == null ? const CircularProgressIndicator() : Text(_error!))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Text('Récords personales', style: Theme.of(context).textTheme.titleLarge),
                if (records.isEmpty) const Text('Este atleta aún no tiene récords.'),
                ...records.map(
                  (record) => ListTile(
                    title: Text(record.exerciseName),
                    subtitle: Text('${record.weightDisplay} · ${record.reps} repeticiones'),
                  ),
                ),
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
                  RoutineTable.typed(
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
