import 'package:flutter/material.dart';

class RoutineExerciseEditor extends StatefulWidget {
  final Map<String, dynamic>? exercise;
  final bool isNew;

  const RoutineExerciseEditor({
    super.key,
    this.exercise,
    this.isNew = false,
  });

  @override
  State<RoutineExerciseEditor> createState() => _RoutineExerciseEditorState();
}

class _RoutineExerciseEditorState extends State<RoutineExerciseEditor> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _weekController;
  late final TextEditingController _dayNumberController;
  late final TextEditingController _dayController;
  late final TextEditingController _orderController;
  late final TextEditingController _exerciseController;
  late final TextEditingController _restController;
  late final TextEditingController _warmupController;
  late final TextEditingController _notesController;
  final List<_SetControllers> _sets = [];

  static TextEditingController _controller(dynamic value) =>
      TextEditingController(text: value?.toString() ?? '');

  static String _minutes(dynamic seconds) {
    if (seconds == null) return '';
    return ((seconds as num) / 60).toString();
  }

  List<Map<String, dynamic>> _existingSets(Map<String, dynamic>? exercise) {
    if (exercise == null) return [{}];
    final details = (exercise['set_details'] as List<dynamic>? ?? const [])
        .cast<Map<String, dynamic>>();
    if (details.isNotEmpty) return details;
    final count = exercise['sets'] as int? ?? 1;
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
    _weekController = _controller(exercise?['week_number'] ?? 1);
    _dayNumberController = _controller(exercise?['day_number'] ?? 1);
    _dayController = _controller(exercise?['day'] ?? '');
    _orderController = _controller(exercise?['sort_order'] ?? 1);
    _exerciseController = _controller(exercise?['exercise_name'] ?? '');
    _restController = _controller(_minutes(exercise?['rest_seconds']));
    _warmupController = _controller(exercise?['warmup_notes']);
    _notesController = _controller(exercise?['notes']);
    for (final set in _existingSets(exercise)) {
      _sets.add(_SetControllers(set));
    }
  }

  @override
  void dispose() {
    _weekController.dispose();
    _dayNumberController.dispose();
    _dayController.dispose();
    _orderController.dispose();
    _exerciseController.dispose();
    _restController.dispose();
    _warmupController.dispose();
    _notesController.dispose();
    for (final set in _sets) {
      set.dispose();
    }
    super.dispose();
  }

  String? _positiveInteger(String? value, String label) {
    final parsed = int.tryParse(value ?? '');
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

  void _save() {
    if (!_formKey.currentState!.validate()) return;
    final restMinutes = double.tryParse(
      _restController.text.trim().replaceAll(',', '.'),
    );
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
    Navigator.of(context).pop({
      'week_number': int.parse(_weekController.text),
      'day_number': int.parse(_dayNumberController.text),
      'day': _dayController.text.trim(),
      'sort_order': int.parse(_orderController.text),
      'exercise_name': _exerciseController.text.trim(),
      'rest_seconds':
          restMinutes == null ? null : (restMinutes * 60).round(),
      'warmup_notes':
          _warmupController.text.trim().isEmpty ? null : _warmupController.text.trim(),
      'notes': _notesController.text.trim().isEmpty ? null : _notesController.text.trim(),
      'set_details': setDetails,
    });
  }

  Widget _field({
    required String label,
    required TextEditingController controller,
    String? Function(String?)? validator,
    TextInputType? keyboardType,
    int? maxLines = 1,
    int? maxLength,
  }) {
    return TextFormField(
      controller: controller,
      keyboardType: keyboardType,
      maxLines: maxLines,
      maxLength: maxLength,
      decoration: InputDecoration(labelText: label),
      validator: validator,
    );
  }

  @override
  Widget build(BuildContext context) {
    final dialogWidth = MediaQuery.sizeOf(context).width - 48;
    return AlertDialog(
      title: Text(widget.isNew ? 'Agregar ejercicio' : 'Editar ejercicio'),
      content: SizedBox(
        width: dialogWidth < 640 ? dialogWidth : 640,
        child: Form(
          key: _formKey,
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: _field(
                        label: 'Semana',
                        controller: _weekController,
                        keyboardType: TextInputType.number,
                        validator: (value) => _positiveInteger(value, 'Semana'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _field(
                        label: 'Día',
                        controller: _dayNumberController,
                        keyboardType: TextInputType.number,
                        validator: (value) => _positiveInteger(value, 'Día'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _field(
                        label: 'Orden',
                        controller: _orderController,
                        keyboardType: TextInputType.number,
                        validator: (value) => _positiveInteger(value, 'Orden'),
                      ),
                    ),
                  ],
                ),
                _field(
                  label: 'Sesión (ej. LUNES - PUSH)',
                  controller: _dayController,
                  maxLength: 120,
                  validator: (value) => _required(value, 'Sesión'),
                ),
                _field(
                  label: 'Ejercicio',
                  controller: _exerciseController,
                  maxLength: 200,
                  validator: (value) => _required(value, 'Ejercicio'),
                ),
                Row(
                  children: [
                    Expanded(
                      child: _field(
                        label: 'Descanso entre series (min)',
                        controller: _restController,
                        keyboardType: const TextInputType.numberWithOptions(decimal: true),
                        validator: (value) =>
                            _nonNegativeNumber(value, 'Descanso'),
                      ),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: _field(
                        label: 'Entrada en calor',
                        controller: _warmupController,
                        maxLength: 1000,
                      ),
                    ),
                  ],
                ),
                _field(
                  label: 'Notas',
                  controller: _notesController,
                  maxLength: 1000,
                ),
                const SizedBox(height: 16),
                Row(
                  children: [
                    Text('Series', style: Theme.of(context).textTheme.titleMedium),
                    const Spacer(),
                    TextButton.icon(
                      onPressed: () => setState(() => _sets.add(_SetControllers({}))),
                      icon: const Icon(Icons.add),
                      label: const Text('Agregar serie'),
                    ),
                  ],
                ),
                for (var index = 0; index < _sets.length; index++)
                  _setRow(index),
              ],
            ),
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Cancelar'),
        ),
        FilledButton(
          onPressed: _save,
          child: const Text('Aplicar'),
        ),
      ],
    );
  }

  Widget _setRow(int index) {
    final set = _sets[index];
    final keyboard = const TextInputType.numberWithOptions(decimal: true);
    return Row(
      children: [
        SizedBox(width: 50, child: Text('Serie ${index + 1}')),
        Expanded(
          child: _field(
            label: 'KG',
            controller: set.weight,
            keyboardType: keyboard,
            validator: (value) {
              if (value == null || value.trim().isEmpty) return 'Completa KG.';
              return _nonNegativeNumber(value, 'KG');
            },
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: _field(
            label: 'Reps',
            controller: set.repetitions,
            keyboardType: TextInputType.number,
            validator: (value) => _positiveInteger(value, 'Repeticiones'),
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: _field(
            label: 'RPE',
            controller: set.rpe,
            keyboardType: keyboard,
            validator: (value) => _nonNegativeNumber(value, 'RPE'),
          ),
        ),
        IconButton(
          tooltip: 'Quitar serie',
          onPressed: _sets.length <= 1
              ? null
              : () => setState(() {
                    _sets.removeAt(index).dispose();
                  }),
          icon: const Icon(Icons.remove_circle_outline),
        ),
      ],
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
