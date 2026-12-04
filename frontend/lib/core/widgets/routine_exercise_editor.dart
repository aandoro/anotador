import 'package:flutter/material.dart';

import '../constants/app_colors.dart';

class RoutineExerciseEditor extends StatefulWidget {
  final Map<String, dynamic>? exercise;
  final bool isNew;
  final bool setsOnly;
  final Future<void> Function(Map<String, dynamic> edited)? onApply;

  const RoutineExerciseEditor({
    super.key,
    this.exercise,
    this.isNew = false,
    this.setsOnly = false,
    this.onApply,
  });

  @override
  State<RoutineExerciseEditor> createState() => _RoutineExerciseEditorState();
}

class _RoutineExerciseEditorState extends State<RoutineExerciseEditor> {
  final _formKey = GlobalKey<FormState>();
  TextEditingController? _weekController;
  TextEditingController? _dayNumberController;
  TextEditingController? _dayController;
  TextEditingController? _orderController;
  TextEditingController? _exerciseController;
  TextEditingController? _notesController;
  final List<_SetControllers> _sets = [];
  bool _saving = false;
  String? _submitError;

  static TextEditingController _controller(dynamic value) =>
      TextEditingController(text: value?.toString() ?? '');

  List<Map<String, dynamic>> _existingSets(Map<String, dynamic>? exercise) {
    if (exercise == null) return [{}];
    final details = (exercise['set_details'] as List<dynamic>? ?? const [])
        .map((item) => Map<String, dynamic>.from(item as Map))
        .toList();
    if (details.isNotEmpty) return details;
    final rawCount = exercise['sets'] as int? ?? 1;
    final count = rawCount < 1 ? 1 : rawCount;
    return List.generate(
      count,
      (_) => {
        'weight_kg': exercise['weight_kg'],
        'repetitions': exercise['repetitions'],
        'rir_rpe': exercise['rir_rpe'],
      },
    );
  }

  @override
  void initState() {
    super.initState();
    final exercise = widget.exercise;
    if (!widget.setsOnly) {
      _weekController = _controller(exercise?['week_number'] ?? 1);
      _dayNumberController = _controller(exercise?['day_number'] ?? 1);
      _dayController = _controller(exercise?['day'] ?? '');
      _orderController = _controller(exercise?['sort_order'] ?? 1);
      _exerciseController = _controller(exercise?['exercise_name'] ?? '');
      _notesController = _controller(exercise?['notes']);
    }
    for (final set in _existingSets(exercise)) {
      _sets.add(_SetControllers(set));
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
    if (parsed == null || parsed <= 0) return '$label debe ser un entero positivo.';
    return null;
  }

  String? _nonNegativeNumber(String? value, String label) {
    if (value == null || value.trim().isEmpty) return null;
    final parsed = double.tryParse(value.replaceAll(',', '.'));
    if (parsed == null || !parsed.isFinite || parsed < 0) {
      return '$label debe ser un número mayor o igual a cero.';
    }
    return null;
  }

  String? _required(String? value, String label) =>
      value == null || value.trim().isEmpty ? '$label es obligatorio.' : null;

  Future<void> _save() async {
    if (!_formKey.currentState!.validate()) return;
    final setDetails = <Map<String, dynamic>>[];
    for (var index = 0; index < _sets.length; index++) {
      final set = _sets[index];
      final weight = double.tryParse(set.weight.text.trim().replaceAll(',', '.'));
      final repetitions = int.tryParse(set.repetitions.text.trim());
      final rpeText = set.rpe.text.trim().replaceAll(',', '.');
      setDetails.add({
        'set_number': index + 1,
        'weight_kg': weight,
        'repetitions': repetitions,
        'rir_rpe': rpeText.isEmpty ? null : double.tryParse(rpeText),
      });
    }
    final edited = widget.setsOnly
        ? <String, dynamic>{
            'week_number': widget.exercise?['week_number'] ?? 1,
            'day_number': widget.exercise?['day_number'] ?? 1,
            'day': widget.exercise?['day'] ?? '',
            'sort_order': widget.exercise?['sort_order'] ?? 1,
            'exercise_name': widget.exercise?['exercise_name'] ?? '',
            'rest_seconds': widget.exercise?['rest_seconds'],
            'warmup_notes': widget.exercise?['warmup_notes'],
            'notes': widget.exercise?['notes'],
            'set_details': setDetails,
          }
        : <String, dynamic>{
            'week_number': int.parse(_weekController!.text.trim()),
            'day_number': int.parse(_dayNumberController!.text.trim()),
            'day': _dayController!.text.trim(),
            'sort_order': int.parse(_orderController!.text.trim()),
            'exercise_name': _exerciseController!.text.trim(),
            'rest_seconds': widget.exercise?['rest_seconds'],
            'warmup_notes': widget.exercise?['warmup_notes'],
            'notes': _notesController!.text.trim().isEmpty
                ? null
                : _notesController!.text.trim(),
            'set_details': setDetails,
          };

    if (widget.onApply == null) {
      Navigator.of(context).pop(edited);
      return;
    }

    setState(() {
      _saving = true;
      _submitError = null;
    });
    try {
      await widget.onApply!(edited);
      if (!mounted) return;
      Navigator.of(context).pop(edited);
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
        counterText: counterText,
        errorMaxLines: 2,
      ),
      validator: validator,
    );
  }

  Widget _buildReadOnlySummary(BuildContext context) {
    final exerciseName = (widget.exercise?['exercise_name'] as String?)?.trim() ?? '';
    final weekNumber = widget.exercise?['week_number'] ?? 1;
    final dayNumber = widget.exercise?['day_number'] ?? 1;
    final sortOrder = widget.exercise?['sort_order'] ?? 1;
    final session = (widget.exercise?['day'] as String?)?.trim() ?? '';
    final metadataLine = session.isEmpty
        ? 'Semana $weekNumber · Día $dayNumber · Orden $sortOrder'
        : 'Semana $weekNumber · Día $dayNumber · $session · Orden $sortOrder';
    final notes = (widget.exercise?['notes'] as String?)?.trim() ?? '';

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
        ? 'Editar series'
        : (widget.isNew ? 'Agregar ejercicio' : 'Editar ejercicio');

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
                            TextButton.icon(
                              onPressed: _saving
                                  ? null
                                  : () => setState(
                                        () => _sets.add(_SetControllers(const {})),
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
                : Text(widget.onApply != null ? 'Guardar' : 'Aplicar'),
          ),
        ],
      ),
    );
  }

  Widget _setRow(int index) {
    final set = _sets[index];
    const decimalKeyboard = TextInputType.numberWithOptions(decimal: true);

    final weightField = _field(
      label: 'KG',
      controller: set.weight,
      keyboardType: decimalKeyboard,
      validator: (value) {
        if (value == null || value.trim().isEmpty) return 'Completa KG.';
        return _nonNegativeNumber(value, 'KG');
      },
    );
    final repsField = _field(
      label: 'Reps',
      controller: set.repetitions,
      keyboardType: TextInputType.number,
      validator: (value) => _positiveInteger(value, 'Repeticiones'),
    );
    final rpeField = _field(
      label: 'RPE',
      controller: set.rpe,
      keyboardType: decimalKeyboard,
      validator: (value) => _nonNegativeNumber(value, 'RPE'),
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
          return Row(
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
              const SizedBox(width: 4),
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: removeButton,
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
                  removeButton,
                ],
              ),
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

  _SetControllers(Map<String, dynamic> set)
      : weight = TextEditingController(text: set['weight_kg']?.toString() ?? ''),
        repetitions =
            TextEditingController(text: set['repetitions']?.toString() ?? ''),
        rpe = TextEditingController(text: set['rir_rpe']?.toString() ?? '');

  void dispose() {
    weight.dispose();
    repetitions.dispose();
    rpe.dispose();
  }
}
