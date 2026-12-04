import 'package:flutter/material.dart';

class RoutineTable extends StatelessWidget {
  final List<Map<String, dynamic>> exercises;
  final ValueChanged<int>? onEdit;
  final ValueChanged<int>? onRemove;

  const RoutineTable({
    super.key,
    required this.exercises,
    this.onEdit,
    this.onRemove,
  });

  List<Map<String, dynamic>> _sets(Map<String, dynamic> exercise) {
    final details = (exercise['set_details'] as List<dynamic>? ?? const [])
        .cast<Map<String, dynamic>>();
    if (details.isNotEmpty) return details;
    final count = exercise['sets'] as int? ?? 0;
    return List.generate(
      count,
      (index) => {
        'set_number': index + 1,
        'weight_kg': exercise['weight_kg'],
        'repetitions': exercise['repetitions'],
        'rir_rpe': exercise['rir_rpe'],
      },
    );
  }

  String _rest(int? seconds) {
    if (seconds == null) return '—';
    return seconds % 60 == 0 ? '${seconds ~/ 60} min' : '$seconds seg';
  }

  Widget _textCell(String? value, {double width = 180}) {
    final text = value ?? '';
    return ConstrainedBox(
      constraints: BoxConstraints(maxWidth: width),
      child: Tooltip(
        message: text,
        child: Text(
          text.isEmpty ? '—' : text,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final setCount = exercises.fold<int>(
      0,
      (maxCount, exercise) => _sets(exercise).length > maxCount
          ? _sets(exercise).length
          : maxCount,
    );
    final sortedExercises = exercises.asMap().entries.toList()
      ..sort((a, b) {
        final week = ((a.value['week_number'] as int? ?? 1)
            .compareTo(b.value['week_number'] as int? ?? 1));
        if (week != 0) return week;
        final day = ((a.value['day_number'] as int? ?? 1)
            .compareTo(b.value['day_number'] as int? ?? 1));
        if (day != 0) return day;
        return (a.value['sort_order'] as int? ?? 1)
            .compareTo(b.value['sort_order'] as int? ?? 1);
      });

    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      child: DataTable(
        columnSpacing: 18,
        headingRowHeight: 52,
        dataRowMinHeight: 54,
        dataRowMaxHeight: 72,
        columns: [
          const DataColumn(label: Text('Semana')),
          const DataColumn(label: Text('Día')),
          const DataColumn(label: Text('Sesión')),
          const DataColumn(label: Text('Orden')),
          const DataColumn(label: Text('Ejercicio')),
          const DataColumn(label: Text('Descanso')),
          ...List.generate(
            setCount,
            (index) => DataColumn(
              label: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Text('Serie ${index + 1}'),
                  const Text('kg · reps · RPE'),
                ],
              ),
            ),
          ),
          const DataColumn(label: Text('Entrada en calor')),
          const DataColumn(label: Text('Notas')),
          if (onEdit != null || onRemove != null)
            const DataColumn(label: Text('Acciones')),
        ],
        rows: sortedExercises.map((entry) {
          final exercise = entry.value;
          final sets = _sets(exercise);
          final restSeconds = exercise['rest_seconds'] as int?;
          return DataRow(
            cells: [
              DataCell(Text('${exercise['week_number'] ?? 1}')),
              DataCell(Text('${exercise['day_number'] ?? 1}')),
              DataCell(_textCell(exercise['day'] as String?, width: 160)),
              DataCell(Text('${exercise['sort_order'] ?? ''}')),
              DataCell(_textCell(
                exercise['exercise_name'] as String?,
                width: 240,
              )),
              DataCell(Text(_rest(restSeconds))),
              ...List.generate(setCount, (index) {
                if (index >= sets.length) return const DataCell(Text('—'));
                final set = sets[index];
                final rpe = set['rir_rpe'];
                return DataCell(
                  Text(
                    '${set['weight_kg']} · ${set['repetitions']}'
                    '${rpe == null ? '' : ' · $rpe'}',
                  ),
                );
              }),
              DataCell(_textCell(exercise['warmup_notes'] as String?)),
              DataCell(_textCell(exercise['notes'] as String?)),
              if (onEdit != null || onRemove != null)
                DataCell(
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (onEdit != null)
                        IconButton(
                          tooltip: 'Editar ejercicio',
                          onPressed: () => onEdit!(entry.key),
                          icon: const Icon(Icons.edit_outlined),
                        ),
                      if (onRemove != null)
                        IconButton(
                          tooltip: 'Quitar ejercicio',
                          onPressed: () => onRemove!(entry.key),
                          icon: const Icon(Icons.delete_outline),
                        ),
                    ],
                  ),
                ),
            ],
          );
        }).toList(),
      ),
    );
  }
}
