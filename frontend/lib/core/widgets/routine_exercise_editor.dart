import 'package:flutter/material.dart';

import '../../features/trainer/data/models/trainer_models.dart';
import '../../features/trainer/domain/entities/trainer_entities.dart';
import '../constants/app_colors.dart';

class RoutineExerciseEditor extends StatefulWidget {
  final Map<String, dynamic>? _legacyExercise;
  final RoutineExercise? _typedExercise;
  final bool isNew;
  final bool setsOnly;
  final bool completing;
  final Future<void> Function(Map<String, dynamic> edited)? _legacyOnApply;
  final Future<void> Function(RoutineExercise edited)? _typedOnApply;
  final bool _isTyped;

  const RoutineExerciseEditor({
    super.key,
    Map<String, dynamic>? exercise,
    this.isNew = false,
    this.setsOnly = false,
    this.completing = false,
    Future<void> Function(Map<String, dynamic> edited)? onApply,
  })  : _legacyExercise = exercise,
        _typedExercise = null,
        _legacyOnApply = onApply,
        _typedOnApply = null,
        _isTyped = false;

  const RoutineExerciseEditor.typed({
    super.key,
    RoutineExercise? exercise,
    this.isNew = false,
    this.setsOnly = false,
    this.completing = false,
    Future<void> Function(RoutineExercise edited)? onApply,
  })  : _typedExercise = exercise,
        _legacyExercise = null,
        _typedOnApply = onApply,
        _legacyOnApply = null,
        _isTyped = true;

  @override
  State<RoutineExerciseEditor> createState() => _RoutineExerciseEditorState();
}

String _formatNumberValue(Object? value) {
  if (value == null) return '';
  if (value is int) return '$value';
  if (value is num) {
    if (value == value.toInt()) return '${value.toInt()}';
    return '$value';
  }
  final parsed = num.tryParse(value.toString());
  if (parsed != null) {
    if (parsed == parsed.toInt()) return '${parsed.toInt()}';
    return '$parsed';
  }
  return '$value';
}

class _RoutineExerciseEditorState extends State<RoutineExerciseEditor> {
  final _formKey = GlobalKey<FormState>();
  RoutineExercise? _initialExercise;
  TextEditingController? _weekController;
  TextEditingController? _dayNumberController;
  TextEditingController? _dayController;
  TextEditingController? _orderController;
  TextEditingController? _exerciseController;
  TextEditingController? _notesController;
  final List<_SetControllers> _sets = [];
  bool _saving = false;
  String? _submitError;

  static TextEditingController _controller(Object? value) =>
      TextEditingController(text: value?.toString() ?? '');

  List<RoutineSet> _existingSets(RoutineExercise? exercise) {
    if (exercise == null) return const [RoutineSet(setNumber: 1)];
    final effective = exercise.effectiveSets;
    if (effective.isNotEmpty) return effective;
    return const [RoutineSet(setNumber: 1)];
  }

  @override
  void initState() {
    super.initState();
    _initialExercise = widget._typedExercise ??
        (widget._legacyExercise == null
            ? null
            : RoutineExerciseModel.fromJson(widget._legacyExercise!));
    final exercise = _initialExercise;
    final isCompleted = exercise?.effectivelyCompleted ?? false;
    if (!widget.setsOnly) {
      _weekController = _controller(exercise?.weekNumber ?? 1);
      _dayNumberController = _controller(exercise?.dayNumber ?? 1);
      _dayController = _controller(exercise?.day ?? '');
      _orderController = _controller(exercise?.effectiveSortOrder ?? 1);
      _exerciseController = _controller(exercise?.exerciseName ?? '');
      _notesController = _controller(exercise?.notes);
    }
    for (final set in _existingSets(exercise)) {
      _sets.add(
        _SetControllers(
          set,
          setsOnly: widget.setsOnly,
          isCompleted: isCompleted,
        ),
      );
    }
  }

  @override
  void dispose() {
    _weekController?.dispose();
    _dayNumberController?.dispose();
    _dayController?.dispose();
    _orderController?.dispose();
    _exerciseController?.dispose();
    _notesController?.dispose();
    for (final set in _sets) {
      set.dispose();
    }
    super.dispose();
  }

  String? _positiveInteger(String? value, String label) {
    final parsed = int.tryParse((value ?? '').trim());
    if (parsed == null || parsed <= 0) {
      return '$label debe ser un entero positivo.';
    }
    return null;
  }

  String? _weightValidator(String? value, {required bool required}) {
    final trimmed = (value ?? '').trim();
    if (trimmed.isEmpty) {
      return required ? 'Completa KG.' : null;
    }
    final parsed = double.tryParse(trimmed.replaceAll(',', '.'));
    if (parsed == null || !parsed.isFinite || parsed < 0) {
      return 'KG debe ser un número mayor o igual a cero.';
    }
    return null;
  }

  String? _rpeValidator(String? value, {required bool required}) {
    final trimmed = (value ?? '').trim();
    if (trimmed.isEmpty) {
      return required ? 'Completa RPE.' : null;
    }
    final parsed = double.tryParse(trimmed.replaceAll(',', '.'));
    if (parsed == null || !parsed.isFinite || parsed < 1 || parsed > 10) {
      return 'RPE debe estar entre 1 y 10.';
    }
    return null;
  }

  String? _coachRepsValidator(String? value) {
    final trimmed = (value ?? '').trim();
    if (trimmed.isEmpty) return 'Reps es obligatorio.';
    final match = RegExp(r'^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$').firstMatch(trimmed);
    if (match == null) {
      return 'Usa un entero o rango válido (ej. 8-10).';
    }
    final first = int.tryParse(match.group(1)!);
    if (first == null || first < 1) {
      return 'Las repeticiones deben ser >= 1.';
    }
    final secondRaw = match.group(2);
    if (secondRaw != null) {
      final second = int.tryParse(secondRaw);
      if (second == null || second < 1) {
        return 'Las repeticiones deben ser >= 1.';
      }
      if (first > second) {
        return 'El rango debe ir de menor a mayor (ej. 8-10).';
      }
    }
    return null;
  }

  Object? _parseCoachReps(String raw) {
    final match = RegExp(r'^\s*(\d+)\s*(?:-\s*(\d+)\s*)?$').firstMatch(raw);
    if (match == null) return null;
    final first = int.tryParse(match.group(1)!);
    if (first == null || first < 1) return null;
    final secondRaw = match.group(2);
    if (secondRaw == null) return first;
    final second = int.tryParse(secondRaw);
    if (second == null || second < 1 || first > second) return null;
    return first == second ? first : '$first-$second';
  }

  String? _required(String? value, String label) =>
      value == null || value.trim().isEmpty ? '$label es obligatorio.' : null;

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    final setDetails = <RoutineSetModel>[];
    for (var index = 0; index < _sets.length; index++) {
      final set = _sets[index];
      final weightText = set.weight.text.trim().replaceAll(',', '.');
      final weight = weightText.isEmpty ? null : double.tryParse(weightText);
      final repetitions = widget.setsOnly
          ? int.tryParse(set.repetitions.text.trim())
          : _parseCoachReps(set.repetitions.text);
      final rpeText = set.rpe.text.trim().replaceAll(',', '.');
      setDetails.add(
        RoutineSetModel(
          setNumber: index + 1,
          weightKg: weight,
          repetitions: repetitions,
          rirRpe: rpeText.isEmpty ? null : double.tryParse(rpeText),
        ),
      );
    }

    final initial = _initialExercise;
    final editedModel = widget.setsOnly
        ? RoutineExerciseModel(
            id: initial?.id,
            weekNumber: initial?.weekNumber ?? 1,
            dayNumber: initial?.dayNumber ?? 1,
            day: initial?.day ?? '',
            sortOrder: initial?.effectiveSortOrder ?? 1,
            exerciseName: initial?.exerciseName ?? '',
            restSeconds: initial?.restSeconds,
            warmupNotes: initial?.warmupNotes,
            notes: initial?.notes,
            setDetails: setDetails,
          )
        : RoutineExerciseModel(
            id: initial?.id,
            lineageId: initial?.lineageId,
            completedAt: initial?.completedAt,
            isCompleted: initial?.isCompleted ?? false,
            weekNumber: int.parse(_weekController!.text.trim()),
            dayNumber: int.parse(_dayNumberController!.text.trim()),
            day: _dayController!.text.trim(),
            sortOrder: int.parse(_orderController!.text.trim()),
            exerciseName: _exerciseController!.text.trim(),
            restSeconds: initial?.restSeconds,
            warmupNotes: initial?.warmupNotes,
            notes: _notesController!.text.trim().isEmpty
                ? null
                : _notesController!.text.trim(),
            setDetails: setDetails,
          );

    final hasOnApply =
        widget._typedOnApply != null || widget._legacyOnApply != null;
    if (!hasOnApply) {
      Navigator.of(context).pop(
        widget._isTyped ? editedModel : editedModel.toJson(),
      );
      return;
    }

    setState(() {
      _saving = true;
      _submitError = null;
    });
    try {
      if (widget._isTyped) {
        await widget._typedOnApply!(editedModel);
        if (!mounted) return;
        Navigator.of(context).pop(editedModel);
      } else {
        final editedMap = editedModel.toJson();
        await widget._legacyOnApply!(editedMap);
        if (!mounted) return;
        Navigator.of(context).pop(editedMap);
      }
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _submitError = error.toString();
      });
    }
  }

  Widget _field({
    required String label,
    required TextEditingController controller,
    String? hintText,
    String? Function(String?)? validator,
    TextInputType? keyboardType,
    int? minLines,
    int? maxLines = 1,
    int? maxLength,
    String? counterText,
  }) {
    return TextFormField(
      controller: controller,
      enabled: !_saving,
      keyboardType: keyboardType,
      minLines: minLines,
      maxLines: maxLines,
      maxLength: maxLength,
      decoration: InputDecoration(
        labelText: label,
        hintText: hintText,
        counterText: counterText,
        errorMaxLines: 2,
      ),
      validator: validator,
    );
  }

  Widget _buildReadOnlySummary(BuildContext context) {
    final exercise = _initialExercise;
    final exerciseName = exercise?.exerciseName.trim() ?? '';
    final weekNumber = exercise?.weekNumber ?? 1;
    final dayNumber = exercise?.dayNumber ?? 1;
    final sortOrder = exercise?.effectiveSortOrder ?? 1;
    final session = exercise?.day.trim() ?? '';
    final metadataLine = session.isEmpty
        ? 'Semana $weekNumber · Día $dayNumber · Orden $sortOrder'
        : 'Semana $weekNumber · Día $dayNumber · $session · Orden $sortOrder';
    final notes = exercise?.notes?.trim() ?? '';

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.surfaceVariant,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.outline),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            exerciseName.isEmpty ? 'Ejercicio' : exerciseName,
            style: Theme.of(context).textTheme.titleSmall?.copyWith(
                  fontWeight: FontWeight.bold,
                  color: AppColors.textPrimary,
                ),
          ),
          const SizedBox(height: 4),
          Text(
            metadataLine,
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: AppColors.textSecondary,
                ),
          ),
          if (notes.isNotEmpty) ...[
            const SizedBox(height: 6),
            Text(
              'Notas: $notes',
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: AppColors.textPrimary,
                  ),
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final availableWidth = MediaQuery.sizeOf(context).width - 80;
    final dialogWidth = availableWidth < 200
        ? 200.0
        : (availableWidth > 640 ? 640.0 : availableWidth);
    final titleText = widget.setsOnly
        ? (widget.completing ? 'Completar ejercicio' : 'Editar series')
        : (widget.isNew ? 'Agregar ejercicio' : 'Editar ejercicio');
    final hasOnApply =
        widget._typedOnApply != null || widget._legacyOnApply != null;

    return PopScope(
      canPop: !_saving,
      child: AlertDialog(
        insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 24),
        titlePadding: const EdgeInsets.fromLTRB(24, 20, 24, 12),
        contentPadding: const EdgeInsets.fromLTRB(24, 4, 24, 8),
        actionsPadding: const EdgeInsets.fromLTRB(24, 8, 24, 16),
        title: Text(titleText),
        content: SizedBox(
          width: dialogWidth,
          child: Form(
            key: _formKey,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Flexible(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.symmetric(vertical: 12),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (widget.setsOnly)
                          _buildReadOnlySummary(context)
                        else ...[
                          Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Expanded(
                                child: _field(
                                  label: 'Semana',
                                  controller: _weekController!,
                                  keyboardType: TextInputType.number,
                                  validator: (value) =>
                                      _positiveInteger(value, 'Semana'),
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: _field(
                                  label: 'Día',
                                  controller: _dayNumberController!,
                                  keyboardType: TextInputType.number,
                                  validator: (value) =>
                                      _positiveInteger(value, 'Día'),
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: _field(
                                  label: 'Orden',
                                  controller: _orderController!,
                                  keyboardType: TextInputType.number,
                                  validator: (value) =>
                                      _positiveInteger(value, 'Orden'),
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 14),
                          _field(
                            label: 'Sesión (ej. LUNES - PUSH)',
                            controller: _dayController!,
                            maxLength: 120,
                            counterText: '',
                            validator: (value) => _required(value, 'Sesión'),
                          ),
                          const SizedBox(height: 14),
                          _field(
                            label: 'Ejercicio',
                            controller: _exerciseController!,
                            maxLength: 200,
                            counterText: '',
                            validator: (value) => _required(value, 'Ejercicio'),
                          ),
                          const SizedBox(height: 14),
                          _field(
                            label: 'Notas',
                            controller: _notesController!,
                            minLines: 1,
                            maxLines: 3,
                            maxLength: 1000,
                          ),
                        ],
                        const SizedBox(height: 16),
                        Wrap(
                          alignment: WrapAlignment.spaceBetween,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          spacing: 8,
                          runSpacing: 4,
                          children: [
                            Text(
                              'Series',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                            if (!widget.setsOnly)
                              TextButton.icon(
                                onPressed: _saving
                                    ? null
                                    : () => setState(
                                          () => _sets.add(
                                            _SetControllers(
                                              RoutineSet(
                                                setNumber: _sets.length + 1,
                                              ),
                                              setsOnly: false,
                                              isCompleted: false,
                                            ),
                                          ),
                                        ),
                                icon: const Icon(Icons.add),
                                label: const Text('Agregar serie'),
                              ),
                          ],
                        ),
                        const SizedBox(height: 8),
                        for (var index = 0; index < _sets.length; index++) ...[
                          if (index > 0) const SizedBox(height: 12),
                          _setRow(index),
                        ],
                      ],
                    ),
                  ),
                ),
                if (_submitError != null) ...[
                  const SizedBox(height: 8),
                  Container(
                    padding: const EdgeInsets.all(10),
                    decoration: BoxDecoration(
                      color: AppColors.error.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(
                        color: AppColors.error.withValues(alpha: 0.5),
                      ),
                    ),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Icon(
                          Icons.error_outline,
                          size: 18,
                          color: AppColors.error,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _submitError!,
                            style: Theme.of(context)
                                .textTheme
                                .bodySmall
                                ?.copyWith(color: AppColors.error),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
        actions: [
          TextButton(
            onPressed: _saving ? null : () => Navigator.of(context).pop(),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: _saving ? null : _save,
            child: _saving
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : Text(
                    widget.completing
                        ? 'Guardar y completar'
                        : (hasOnApply ? 'Guardar' : 'Aplicar'),
                  ),
          ),
        ],
      ),
    );
  }

  Widget _setRow(int index) {
    final set = _sets[index];
    const decimalKeyboard = TextInputType.numberWithOptions(decimal: true);

    final weightField = _field(
      label: widget.setsOnly ? 'KG' : 'KG (opc.)',
      hintText: set.weightHint,
      controller: set.weight,
      keyboardType: decimalKeyboard,
      validator: (value) => _weightValidator(value, required: widget.setsOnly),
    );
    final repsField = _field(
      label: 'Reps',
      hintText: set.repsHint,
      controller: set.repetitions,
      keyboardType: widget.setsOnly ? TextInputType.number : TextInputType.text,
      validator: widget.setsOnly
          ? (value) => _positiveInteger(value, 'Repeticiones')
          : _coachRepsValidator,
    );
    final rpeField = _field(
      label: widget.setsOnly ? 'RPE' : 'RPE (opc.)',
      hintText: set.rpeHint,
      controller: set.rpe,
      keyboardType: decimalKeyboard,
      validator: (value) => _rpeValidator(value, required: widget.setsOnly),
    );

    final removeButton = IconButton(
      tooltip: 'Quitar serie',
      constraints: const BoxConstraints(minWidth: 36, minHeight: 36),
      padding: EdgeInsets.zero,
      visualDensity: VisualDensity.compact,
      onPressed: (_saving || _sets.length <= 1)
          ? null
          : () => setState(() {
                _sets.removeAt(index).dispose();
              }),
      icon: const Icon(Icons.remove_circle_outline),
    );

    return LayoutBuilder(
      builder: (context, constraints) {
        if (constraints.maxWidth >= 400) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (set.targetLabel != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text(
                    set.targetLabel!,
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: AppColors.textSecondary,
                        ),
                  ),
                ),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(
                    width: 64,
                    child: Padding(
                      padding: const EdgeInsets.only(top: 16),
                      child: Text('Serie ${index + 1}'),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(child: weightField),
                  const SizedBox(width: 8),
                  Expanded(child: repsField),
                  const SizedBox(width: 8),
                  Expanded(child: rpeField),
                  if (!widget.setsOnly) ...[
                    const SizedBox(width: 4),
                    Padding(
                      padding: const EdgeInsets.only(top: 10),
                      child: removeButton,
                    ),
                  ],
                ],
              ),
            ],
          );
        }

        return Container(
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(
            color: AppColors.surfaceVariant,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.outline),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      'Serie ${index + 1}',
                      style: Theme.of(context).textTheme.labelLarge,
                    ),
                  ),
                  if (!widget.setsOnly) removeButton,
                ],
              ),
              if (set.targetLabel != null) ...[
                const SizedBox(height: 2),
                Text(
                  set.targetLabel!,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                        color: AppColors.textSecondary,
                      ),
                ),
              ],
              const SizedBox(height: 8),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Expanded(child: weightField),
                  const SizedBox(width: 8),
                  Expanded(child: repsField),
                  const SizedBox(width: 8),
                  Expanded(child: rpeField),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}

class _SetControllers {
  final TextEditingController weight;
  final TextEditingController repetitions;
  final TextEditingController rpe;
  final String? weightHint;
  final String? repsHint;
  final String? rpeHint;
  final String? targetLabel;

  _SetControllers(
    RoutineSet set, {
    required bool setsOnly,
    required bool isCompleted,
  })  : weight = TextEditingController(
          text: set.weightKg == null ? '' : _formatNumberValue(set.weightKg),
        ),
        repetitions = TextEditingController(
          text: _initialRepsText(
            set,
            setsOnly: setsOnly,
            isCompleted: isCompleted,
          ),
        ),
        rpe = TextEditingController(
          text: set.rirRpe == null ? '' : _formatNumberValue(set.rirRpe),
        ),
        weightHint = setsOnly && set.weightKg == null ? 'kg' : null,
        repsHint = setsOnly
            ? _initialRepsHint(set, isCompleted: isCompleted)
            : '8 o 8-10',
        rpeHint = setsOnly && set.rirRpe == null ? '1-10' : null,
        targetLabel = setsOnly ? _buildTargetLabel(set) : null;

  static String _initialRepsText(
    RoutineSet set, {
    required bool setsOnly,
    required bool isCompleted,
  }) {
    final raw = set.repetitions?.toString() ?? '';
    if (!setsOnly || isCompleted) return raw;
    if (raw.contains('-')) return '';
    return raw;
  }

  static String? _initialRepsHint(
    RoutineSet set, {
    required bool isCompleted,
  }) {
    if (isCompleted) return null;
    final raw = set.repetitions?.toString() ?? '';
    if (raw.contains('-')) {
      return (set.targetRepetitions ?? set.repetitions)?.toString();
    }
    return null;
  }

  static String? _buildTargetLabel(RoutineSet set) {
    final targetWeight = set.targetWeightKg ?? set.weightKg;
    final targetReps = set.targetRepetitions ?? set.repetitions;
    final targetRpe = set.targetRirRpe ?? set.rirRpe;
    final parts = <String>[];
    if (targetWeight != null) {
      parts.add('${_formatNumberValue(targetWeight)} kg');
    }
    if (targetReps != null) {
      parts.add('$targetReps reps');
    }
    if (targetRpe != null) {
      parts.add('RPE ${_formatNumberValue(targetRpe)}');
    }
    if (parts.isEmpty) return null;
    return 'Objetivo: ${parts.join(' · ')}';
  }

  void dispose() {
    weight.dispose();
    repetitions.dispose();
    rpe.dispose();
  }
}
