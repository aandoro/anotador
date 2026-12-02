import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../../../core/constants/api_endpoints.dart';
import '../../../../core/network/api_client.dart';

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
      if (mounted) setState(() => _detail = result);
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
      await FilePicker.platform.saveFile(
        fileName: filename,
        bytes: Uint8List.fromList(response.bodyBytes),
      );
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$error')));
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
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('El archivo supera el límite de 5 MB.')),
      );
      return;
    }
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
                Text('Rutina activa', style: Theme.of(context).textTheme.titleLarge),
                if (routineExercises.isEmpty)
                  const Text('No hay rutina activa. Exporta una plantilla para comenzar.')
                else
                  ...routineExercises.map((row) {
                    final exercise = row as Map<String, dynamic>;
                    return ListTile(
                      dense: true,
                      title: Text('${exercise['day']} · ${exercise['sort_order']}. ${exercise['exercise_name']}'),
                      subtitle: Text('${exercise['sets']} × ${exercise['repetitions']} · ${exercise['weight_kg']} kg'),
                    );
                  }),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 12,
                  runSpacing: 8,
                  children: [
                    OutlinedButton.icon(
                      onPressed: _busy ? null : _exportRoutine,
                      icon: const Icon(Icons.download_outlined),
                      label: const Text('Exportar XLSX'),
                    ),
                    FilledButton.icon(
                      onPressed: _busy ? null : _importRoutine,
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
