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
  final _emailController = TextEditingController();
  List<Map<String, dynamic>> _relationships = [];
  Map<String, dynamic>? _searchResult;
  bool _loading = true;
  bool _searching = false;
  String? _error;

  ApiClient get _api => context.read<ApiClient>();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _emailController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final result = await _api.get(ApiEndpoints.trainerAthletes) as List<dynamic>;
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

  Future<void> _search() async {
    final email = _emailController.text.trim();
    if (email.isEmpty) return;
    setState(() {
      _searching = true;
      _searchResult = null;
      _error = null;
    });
    try {
      final uri = Uri.parse(ApiEndpoints.trainerSearch)
          .replace(queryParameters: {'email': email});
      final result = await _api.get(uri.toString()) as Map<String, dynamic>;
      if (mounted) setState(() => _searchResult = result);
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _searching = false);
    }
  }

  Future<void> _invite() async {
    try {
      await _api.post(
        ApiEndpoints.trainerInvitations,
        body: {'email': _emailController.text.trim()},
      );
      if (!mounted) return;
      setState(() => _searchResult = null);
      _emailController.clear();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Enlace enviado. La relación se activará al verificar e iniciar sesión.')),
      );
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.toString())));
      }
    }
  }

  Future<void> _requestUnlink(String relationshipId) async {
    try {
      await _api.post(ApiEndpoints.trainerUnlink(relationshipId));
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Solicitud enviada; seguirá activo hasta que la otra persona confirme.')),
      );
      await _load();
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(error.toString())));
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
                  if (widget.isTrainer)
                    TextField(
                      controller: _emailController,
                      keyboardType: TextInputType.emailAddress,
                      decoration: InputDecoration(
                        labelText: 'Buscar por correo exacto',
                        suffixIcon: IconButton(
                          onPressed: _searching ? null : _search,
                          icon: _searching
                              ? const SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : const Icon(Icons.search),
                        ),
                      ),
                      onSubmitted: (_) => _search(),
                    ),
                  if (_error != null) ...[
                    const SizedBox(height: 8),
                    Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
                  ],
                  if (_searchResult != null) _searchCandidate(),
                  const SizedBox(height: 16),
                  if (_relationships.isEmpty)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 24),
                      child: Text('Todavía no tienes una relación activa.'),
                    ),
                  ..._relationships.map(_relationshipTile),
                ],
              ),
            ),
    );
  }

  Widget _searchCandidate() {
    final result = _searchResult!;
    if (!widget.isTrainer) return const SizedBox.shrink();
    if (!result['registered']) {
      if (result['pending_invitation'] == true) {
        return const Card(
          child: ListTile(
            title: Text('Ya hay una invitación pendiente para ese correo.'),
          ),
        );
      }
      if (!result['eligible']) {
        return const Card(
          child: ListTile(title: Text('No hay un atleta disponible para ese correo.')),
        );
      }
      return Card(
        child: ListTile(
          title: const Text('No encontramos una cuenta'),
          subtitle: const Text('Puedes enviar un enlace para registrarse o iniciar sesión.'),
          trailing: IconButton(
            tooltip: 'Enviar enlace',
            onPressed: _invite,
            icon: const Icon(Icons.mail_outline),
          ),
        ),
      );
    }
    if (!result['eligible']) {
      return const Card(
        child: ListTile(title: Text('No hay un atleta disponible para ese correo.')),
      );
    }
    final athlete = result['athlete'] as Map<String, dynamic>;
    return Card(
      child: ListTile(
        title: Text('${athlete['first_name']} ${athlete['last_name']}'),
        subtitle: const Text('Atleta disponible'),
        trailing: IconButton(
          tooltip: 'Enviar invitación',
          onPressed: _invite,
          icon: const Icon(Icons.mail_outline),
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

  @override
  Widget build(BuildContext context) {
    final athlete = _detail?['athlete'] as Map<String, dynamic>?;
    final records = (_detail?['records'] as List<dynamic>?) ?? const [];
    return Scaffold(
      appBar: AppBar(title: Text(athlete == null ? 'Atleta' : '${athlete['first_name']} ${athlete['last_name']}')),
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
                Text('Rutinas', style: Theme.of(context).textTheme.titleLarge),
                const FilledButton(
                  onPressed: null,
                  child: Text('Próximamente'),
                ),
              ],
            ),
    );
  }
}
