import 'package:flutter/material.dart';

import '../constants/app_colors.dart';

class RoutineTable extends StatefulWidget {
  final List<Map<String, dynamic>> exercises;
  final ValueChanged<int>? onEdit;
  final ValueChanged<int>? onRemove;
  final ValueChanged<int>? onToggleComplete;
  final bool busy;
  final bool showHeader;
  final String title;
  final ValueChanged<int>? onWeekChanged;
  final String editTooltip;

  const RoutineTable({
    super.key,
    required this.exercises,
    this.onEdit,
    this.onRemove,
    this.onToggleComplete,
    this.busy = false,
    this.showHeader = true,
    this.title = 'Rutina activa',
    this.onWeekChanged,
    this.editTooltip = 'Editar ejercicio',
  });

  static List<int> availableWeeksOf(List<Map<String, dynamic>> exercises) {
    final weeks = exercises
        .map((exercise) => exercise['week_number'] as int? ?? 1)
        .toSet()
        .toList()
      ..sort();
    return weeks;
  }

  @override
  State<RoutineTable> createState() => _RoutineTableState();
}

class _IndexedExercise {
  final int originalIndex;
  final Map<String, dynamic> exercise;

  const _IndexedExercise(this.originalIndex, this.exercise);
}

class _SessionGroup {
  final int weekNumber;
  final int dayNumber;
  final String sessionName;
  final List<_IndexedExercise> items;

  const _SessionGroup(
    this.weekNumber,
    this.dayNumber,
    this.sessionName,
    this.items,
  );
}

class _RoutineTableState extends State<RoutineTable> {
  int _selectedWeek = 1;
  final Set<String> _expandedSessions = <String>{};
  final Set<int> _initializedWeeks = <int>{};

  @override
  void initState() {
    super.initState();
    _syncState();
  }

  @override
  void didUpdateWidget(covariant RoutineTable oldWidget) {
    super.didUpdateWidget(oldWidget);
    _syncState();
  }

  void _syncState() {
    if (widget.exercises.isEmpty) {
      _expandedSessions.clear();
      _initializedWeeks.clear();
      return;
    }

    final availableWeeks = RoutineTable.availableWeeksOf(widget.exercises);
    if (!availableWeeks.contains(_selectedWeek)) {
      _selectedWeek = availableWeeks.first;
    }

    final validSessionKeys = widget.exercises.map((exercise) {
      final weekNumber = exercise['week_number'] as int? ?? 1;
      final dayNumber = exercise['day_number'] as int? ?? 1;
      return '${weekNumber}_$dayNumber';
    }).toSet();

    final hadExpandedInCurrentWeek =
        _expandedSessions.any((key) => key.startsWith('${_selectedWeek}_'));

    _expandedSessions.retainWhere(validSessionKeys.contains);
    _initializedWeeks.retainWhere(availableWeeks.contains);

    final stillHasExpandedInCurrentWeek =
        _expandedSessions.any((key) => key.startsWith('${_selectedWeek}_'));

    if (!_initializedWeeks.contains(_selectedWeek) ||
        (hadExpandedInCurrentWeek && !stillHasExpandedInCurrentWeek)) {
      _expandFirstSessionOfWeek(_selectedWeek);
    }
  }

  void _expandFirstSessionOfWeek(int week) {
    int? minDay;
    for (final exercise in widget.exercises) {
      final weekNumber = exercise['week_number'] as int? ?? 1;
      if (weekNumber != week) continue;
      final dayNumber = exercise['day_number'] as int? ?? 1;
      if (minDay == null || dayNumber < minDay) {
        minDay = dayNumber;
      }
    }
    if (minDay != null) {
      _expandedSessions.add('${week}_$minDay');
    }
    _initializedWeeks.add(week);
  }

  void _selectWeek(int week) {
    setState(() {
      _selectedWeek = week;
      if (!_initializedWeeks.contains(week)) {
        _expandFirstSessionOfWeek(week);
      }
    });
    widget.onWeekChanged?.call(week);
  }

  void _toggleSession(String sessionKey) {
    setState(() {
      if (_expandedSessions.contains(sessionKey)) {
        _expandedSessions.remove(sessionKey);
      } else {
        _expandedSessions.add(sessionKey);
      }
    });
  }

  List<_SessionGroup> _groupsForWeek(int week) {
    final indexed = widget.exercises
        .asMap()
        .entries
        .map((entry) => _IndexedExercise(entry.key, entry.value))
        .where((item) => (item.exercise['week_number'] as int? ?? 1) == week);

    final grouped = <int, List<_IndexedExercise>>{};
    for (final item in indexed) {
      final dayNumber = item.exercise['day_number'] as int? ?? 1;
      grouped.putIfAbsent(dayNumber, () => <_IndexedExercise>[]).add(item);
    }

    final sortedDays = grouped.keys.toList()..sort();
    return sortedDays.map((dayNumber) {
      final items = grouped[dayNumber]!
        ..sort((a, b) {
          final orderA = a.exercise['sort_order'] as int? ?? 1;
          final orderB = b.exercise['sort_order'] as int? ?? 1;
          final orderCompare = orderA.compareTo(orderB);
          if (orderCompare != 0) return orderCompare;
          return a.originalIndex.compareTo(b.originalIndex);
        });

      var sessionName = '';
      for (final item in items) {
        final day = (item.exercise['day'] as String?)?.trim() ?? '';
        if (day.isNotEmpty) {
          sessionName = day;
          break;
        }
      }

      return _SessionGroup(week, dayNumber, sessionName, items);
    }).toList();
  }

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

  String _formatNumber(dynamic value) {
    if (value == null) return '—';
    if (value is int) return '$value';
    if (value is num) {
      if (value == value.toInt()) {
        return '${value.toInt()}';
      }
      return '$value';
    }
    final parsed = num.tryParse(value.toString());
    if (parsed != null) {
      if (parsed == parsed.toInt()) {
        return '${parsed.toInt()}';
      }
      return '$parsed';
    }
    return '$value';
  }

  Widget _textCell(String? value, {double width = 180}) {
    final text = value ?? '';
    final child = Text(
      text.isEmpty ? '—' : text,
      maxLines: 2,
      overflow: TextOverflow.ellipsis,
    );
    return ConstrainedBox(
      constraints: BoxConstraints(maxWidth: width),
      child: text.isEmpty ? child : Tooltip(message: text, child: child),
    );
  }

  Widget _buildSessionCard(BuildContext context, _SessionGroup group) {
    final sessionKey = '${group.weekNumber}_${group.dayNumber}';
    final isExpanded = _expandedSessions.contains(sessionKey);
    final headerTitle = group.sessionName.isNotEmpty
        ? 'Día ${group.dayNumber} · ${group.sessionName}'
        : 'Día ${group.dayNumber}';
    final completedCount = group.items
        .where(
          (item) =>
              item.exercise['is_completed'] == true ||
              item.exercise['completed_at'] != null,
        )
        .length;
    final exerciseCountLabel = group.items.length == 1
        ? '1 ejercicio'
        : '${group.items.length} ejercicios';
    final subtitleText = completedCount > 0
        ? '$exerciseCountLabel · $completedCount/${group.items.length} completados'
        : exerciseCountLabel;
    final setCount = group.items.fold<int>(
      0,
      (maxCount, item) {
        final count = _sets(item.exercise).length;
        return count > maxCount ? count : maxCount;
      },
    );

    return Card(
      key: ValueKey('routine_session_${group.weekNumber}_${group.dayNumber}'),
      margin: const EdgeInsets.only(bottom: 12),
      clipBehavior: Clip.antiAlias,
      color: AppColors.surface,
      elevation: 2,
      shadowColor: Theme.of(context).shadowColor.withValues(alpha: 0.16),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(
          color: AppColors.cardBorder.withValues(alpha: 0.7),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          InkWell(
            onTap: () => _toggleSession(sessionKey),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 18,
                    backgroundColor: AppColors.primary.withValues(alpha: 0.12),
                    child: const Icon(
                      Icons.fitness_center_outlined,
                      size: 18,
                      color: AppColors.primary,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          headerTitle,
                          style: const TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.bold,
                            color: AppColors.textPrimary,
                          ),
                        ),
                        const SizedBox(height: 2),
                        Text(
                          subtitleText,
                          style: const TextStyle(
                            fontSize: 12.5,
                            color: AppColors.textSecondary,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  Icon(
                    isExpanded
                        ? Icons.keyboard_arrow_up
                        : Icons.keyboard_arrow_down,
                    color: AppColors.textSecondary,
                  ),
                ],
              ),
            ),
          ),
          if (isExpanded) ...[
            const Divider(height: 1, color: AppColors.cardBorder),
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              child: DataTable(
                columnSpacing: 18,
                headingRowHeight: 52,
                dataRowMinHeight: 54,
                dataRowMaxHeight: 72,
                headingTextStyle:
                    Theme.of(context).textTheme.titleSmall?.copyWith(
                          color: AppColors.textPrimary,
                          fontWeight: FontWeight.w600,
                        ),
                dataTextStyle: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      color: AppColors.textPrimary,
                    ),
                columns: [
                  const DataColumn(
                    label: Tooltip(
                      message: 'Estado',
                      child: Icon(
                        Icons.check_circle_outline,
                        size: 18,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ),
                  const DataColumn(label: Text('Orden')),
                  const DataColumn(label: Text('Ejercicio')),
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
                  const DataColumn(label: Text('Notas')),
                  if (widget.onEdit != null || widget.onRemove != null)
                    const DataColumn(label: Text('Acciones')),
                ],
                rows: group.items.map((item) {
                  final exercise = item.exercise;
                  final sets = _sets(exercise);
                  final isCompleted = exercise['is_completed'] == true ||
                      exercise['completed_at'] != null;
                  return DataRow(
                    cells: [
                      widget.onToggleComplete != null
                          ? DataCell(
                              IconButton(
                                tooltip: isCompleted
                                    ? 'Desmarcar ejercicio'
                                    : 'Marcar como completado',
                                onPressed: widget.busy
                                    ? null
                                    : () => widget.onToggleComplete!(
                                          item.originalIndex,
                                        ),
                                icon: Icon(
                                  isCompleted
                                      ? Icons.check_circle
                                      : Icons.radio_button_unchecked,
                                  color: isCompleted
                                      ? AppColors.success
                                      : AppColors.textSecondary,
                                  size: 22,
                                ),
                                visualDensity: VisualDensity.compact,
                              ),
                            )
                          : DataCell(
                              Tooltip(
                                message: isCompleted
                                    ? 'Completado por el atleta'
                                    : 'Pendiente',
                                child: Icon(
                                  isCompleted
                                      ? Icons.check_circle
                                      : Icons.radio_button_unchecked,
                                  color: isCompleted
                                      ? AppColors.success
                                      : AppColors.textSecondary.withValues(
                                          alpha: 0.45,
                                        ),
                                  size: 20,
                                ),
                              ),
                            ),
                      DataCell(Text('${exercise['sort_order'] ?? ''}')),
                      DataCell(
                        _textCell(
                          exercise['exercise_name'] as String?,
                          width: 240,
                        ),
                      ),
                      ...List.generate(setCount, (index) {
                        if (index >= sets.length) {
                          return const DataCell(Text('—'));
                        }
                        final set = sets[index];
                        final rawWeight = set['weight_kg'];
                        final weight =
                            rawWeight == null ? '—' : _formatNumber(rawWeight);
                        final rawReps = set['repetitions'];
                        final repetitions = rawReps == null
                            ? '—'
                            : (rawReps is String
                                ? rawReps
                                : _formatNumber(rawReps));
                        final rawRpe = set['rir_rpe'];
                        final rpe =
                            rawRpe == null ? null : _formatNumber(rawRpe);
                        return DataCell(
                          Text(
                            '$weight · $repetitions'
                            '${rpe == null ? '' : ' · $rpe'}',
                          ),
                        );
                      }),
                      DataCell(_textCell(exercise['notes'] as String?)),
                      if (widget.onEdit != null || widget.onRemove != null)
                        DataCell(
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              if (widget.onEdit != null)
                                IconButton(
                                  tooltip: widget.editTooltip,
                                  onPressed: widget.busy
                                      ? null
                                      : () =>
                                          widget.onEdit!(item.originalIndex),
                                  icon: const Icon(Icons.edit_outlined),
                                ),
                              if (widget.onRemove != null)
                                IconButton(
                                  tooltip: 'Quitar ejercicio',
                                  onPressed: widget.busy
                                      ? null
                                      : () =>
                                          widget.onRemove!(item.originalIndex),
                                  icon: const Icon(Icons.delete_outline),
                                ),
                            ],
                          ),
                        ),
                    ],
                  );
                }).toList(),
              ),
            ),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (widget.exercises.isEmpty) {
      return widget.showHeader
          ? Text(widget.title, style: Theme.of(context).textTheme.titleLarge)
          : const SizedBox.shrink();
    }

    final availableWeeks = RoutineTable.availableWeeksOf(widget.exercises);
    final groups = _groupsForWeek(_selectedWeek);

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      mainAxisSize: MainAxisSize.min,
      children: [
        if (widget.showHeader) ...[
          Text(
            '${widget.title} · Semana $_selectedWeek',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          if (availableWeeks.length > 1) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: availableWeeks.map((week) {
                final isSelected = week == _selectedWeek;
                return ChoiceChip(
                  label: Text('Semana $week'),
                  selected: isSelected,
                  onSelected: (selected) {
                    if (selected) {
                      _selectWeek(week);
                    }
                  },
                  selectedColor: AppColors.primary,
                  checkmarkColor: AppColors.onPrimary,
                  backgroundColor: AppColors.surfaceVariant,
                  side: BorderSide(
                    color: isSelected ? AppColors.primary : AppColors.outline,
                  ),
                  labelStyle: TextStyle(
                    color: isSelected
                        ? AppColors.onPrimary
                        : AppColors.textPrimary,
                    fontWeight:
                        isSelected ? FontWeight.bold : FontWeight.normal,
                    fontSize: 12.5,
                  ),
                  padding: const EdgeInsets.symmetric(horizontal: 4),
                );
              }).toList(),
            ),
          ],
          const SizedBox(height: 8),
          Text(
            'Desliza horizontalmente en cada sesión para ver todas las series y columnas.',
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: AppColors.textSecondary,
                ),
          ),
          const SizedBox(height: 12),
        ],
        ...groups.map((group) => _buildSessionCard(context, group)),
      ],
    );
  }
}
