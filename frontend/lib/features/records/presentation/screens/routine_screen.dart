import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/constants/api_endpoints.dart';
import '../../../../core/network/api_client.dart';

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

  Map<int, Map<int, List<Map<String, dynamic>>>> _groupExercises(
    List<Map<String, dynamic>> exercises,
  ) {
    final grouped = <int, Map<int, List<Map<String, dynamic>>>>{};
    for (final exercise in exercises) {
      final week = exercise['week_number'] as int? ?? 1;
      final dayNumber = exercise['day_number'] as int? ?? 1;
      grouped.putIfAbsent(week, () => {});
      grouped[week]!.putIfAbsent(dayNumber, () => []).add(exercise);
    }
    return grouped;
  }

  List<Map<String, dynamic>> _setDetails(Map<String, dynamic> exercise) {
    final details = (exercise['set_details'] as List<dynamic>? ?? const [])
        .cast<Map<String, dynamic>>();
    if (details.isNotEmpty) return details;

    final setCount = exercise['sets'] as int? ?? 0;
    return List.generate(
      setCount,
      (index) => {
        'set_number': index + 1,
        'weight_kg': exercise['weight_kg'],
        'repetitions': exercise['repetitions'],
        'rir_rpe': exercise['rir_rpe'],
      },
    );
  }

  String _restLabel(int seconds) => seconds % 60 == 0
      ? 'Descanso: ${seconds ~/ 60} min'
      : 'Descanso: $seconds seg';

  Widget _exerciseCard(Map<String, dynamic> exercise) {
    final sets = _setDetails(exercise);
    final rest = exercise['rest_seconds'];
    return Card(
      child: ListTile(
        title: Text(
          '${exercise['sort_order']}. ${exercise['exercise_name']}',
          style: const TextStyle(fontWeight: FontWeight.w600),
        ),
        subtitle: Padding(
          padding: const EdgeInsets.only(top: 8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ...sets.map((set) {
                final rpe = set['rir_rpe'];
                final prescription =
                    'Serie ${set['set_number']}: ${set['weight_kg']} kg × ${set['repetitions']}';
                return Text(
                  rpe == null ? prescription : '$prescription · RPE $rpe',
                );
              }),
              if (rest is int) Text(_restLabel(rest)),
              if (exercise['notes'] != null &&
                  (exercise['notes'] as String).isNotEmpty)
                Text('Notas: ${exercise['notes']}'),
            ],
          ),
        ),
      ),
    );
  }

  Widget _daySection(
    int dayNumber,
    List<Map<String, dynamic>> exercises,
  ) {
    exercises.sort(
      (a, b) => (a['sort_order'] as int).compareTo(b['sort_order'] as int),
    );
    final dayName = exercises.first['day'] as String? ?? 'Día $dayNumber';
    final warmup = exercises
        .map((exercise) => exercise['warmup_notes'] as String?)
        .firstWhere((value) => value != null && value.isNotEmpty, orElse: () => null);

    return Card(
      child: ExpansionTile(
        initiallyExpanded: true,
        title: Text('Día $dayNumber · $dayName'),
        children: [
          if (warmup != null)
            ListTile(
              leading: const Icon(Icons.directions_run),
              title: const Text('Entrada en calor'),
              subtitle: Text(warmup),
            ),
          ...exercises.map(_exerciseCard),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final exercises = (_routine?['exercises'] as List<dynamic>? ?? const [])
        .cast<Map<String, dynamic>>();
    final grouped = _groupExercises(exercises);
    final weekNumbers = grouped.keys.toList()..sort();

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
                        ...weekNumbers.map((weekNumber) {
                          final days = grouped[weekNumber]!;
                          final dayNumbers = days.keys.toList()..sort();
                          return Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Padding(
                                padding: const EdgeInsets.symmetric(vertical: 8),
                                child: Text(
                                  'Semana $weekNumber',
                                  style: Theme.of(context).textTheme.titleLarge,
                                ),
                              ),
                              ...dayNumbers.map(
                                (dayNumber) =>
                                    _daySection(dayNumber, days[dayNumber]!),
                              ),
                            ],
                          );
                        }),
                      ],
                    ),
    );
  }
}
