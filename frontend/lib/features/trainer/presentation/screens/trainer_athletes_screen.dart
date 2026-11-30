import 'dart:async';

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
  final _searchController = TextEditingController();
  Timer? _searchDebounce;
  List<Map<String, dynamic>> _relationships = [];
  List<Map<String, dynamic>> _searchResults = [];
  final List<Map<String, dynamic>> _selectedInvites = [];
  bool _loading = true;
  bool _searching = false;
  bool _sendingInvites = false;
  String? _error;
  int _searchGeneration = 0;

  ApiClient get _api => context.read<ApiClient>();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _searchDebounce?.cancel();
    _searchController.dispose();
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

  void _onSearchChanged(String value) {
    _searchDebounce?.cancel();
    final query = value.trim();
    final generation = ++_searchGeneration;
    setState(() {
      _searching = query.length >= 3;
      _searchResults = [];
      _error = null;
    });
    if (query.length < 3) return;

    _searchDebounce = Timer(const Duration(milliseconds: 350), () async {
      try {
        final uri = Uri.parse(ApiEndpoints.trainerSearch)
            .replace(queryParameters: {'q': query});
        final response =
            await _api.get(uri.toString()) as Map<String, dynamic>;
        final results = (response['athletes'] as List<dynamic>)
            .cast<Map<String, dynamic>>();
        if (mounted && generation == _searchGeneration) {
          setState(() => _searchResults = results);
        }
      } catch (error) {
        if (mounted && generation == _searchGeneration) {
          setState(() => _error = error.toString());
        }
      } finally {
        if (mounted && generation == _searchGeneration) {
          setState(() => _searching = false);
        }
      }
    });
  }

  bool _looksLikeEmail(String value) =>
      RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$').hasMatch(value.trim());

  void _addInvite(Map<String, dynamic> invite) {
    final key = invite['athlete_id'] ?? invite['email'];
    final alreadySelected = _selectedInvites.any(
      (item) => (item['athlete_id'] ?? item['email']) == key,
    );
    _searchDebounce?.cancel();
    _searchGeneration++;
    _searchController.clear();
    setState(() {
      if (!alreadySelected) _selectedInvites.add(invite);
      _searchResults = [];
      _searching = false;
      _error = null;
    });
  }

  Future<void> _sendInvitations() async {
    if (_selectedInvites.isEmpty || _sendingInvites) return;
    setState(() {
      _sendingInvites = true;
      _error = null;
    });
    var sentCount = 0;
    String? relayMessage;
    try {
      for (final invite in List<Map<String, dynamic>>.of(_selectedInvites)) {
        final body = invite.containsKey('athlete_id')
            ? {'athlete_id': invite['athlete_id']}
            : {'email': invite['email']};
        final response = await _api.post(
          ApiEndpoints.trainerInvitations,
          body: body,
        ) as Map<String, dynamic>;
        if (!mounted) return;
        setState(() {
          _selectedInvites.remove(invite);
          _searchResults.removeWhere(
            (athlete) => athlete['id'] == invite['athlete_id'],
          );
        });
        relayMessage = response['message'] as String?;
        sentCount++;
      }
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              sentCount == 1
                  ? relayMessage ?? 'Resend aceptó la invitación.'
                  : 'Resend aceptó $sentCount invitaciones. '
                      'La entrega puede demorar; revisa también spam.',
            ),
          ),
        );
      }
    } catch (error) {
      if (mounted) {
        final message = sentCount == 0
            ? 'No se pudo enviar la invitación: $error'
            : 'Se enviaron $sentCount invitaciones; las restantes fallaron: $error';
        setState(() => _error = message);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(message)),
        );
      }
    } finally {
      if (mounted) setState(() => _sendingInvites = false);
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
                      controller: _searchController,
                      decoration: InputDecoration(
                        labelText: 'Buscar atletas por nombre o apellido',
                        hintText: 'Escribe al menos 3 letras',
                        prefixIcon: const Icon(Icons.search),
                        suffixIcon: _searching
                            ? const Padding(
                                padding: EdgeInsets.all(12),
                                child: SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                ),
                              )
                            : null,
                      ),
                      onChanged: _onSearchChanged,
                    ),
                  if (widget.isTrainer && _searchResults.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    ..._searchResults.map(_searchResultTile),
                  ] else if (widget.isTrainer &&
                      !_searching &&
                      _searchResults.isEmpty &&
                      _looksLikeEmail(_searchController.text)) ...[
                    const SizedBox(height: 8),
                    ListTile(
                      title: Text(_searchController.text.trim()),
                      trailing: IconButton(
                        tooltip: 'Agregar email',
                        onPressed: () => _addInvite({
                          'email': _searchController.text.trim(),
                        }),
                        icon: const Icon(Icons.add_circle_outline),
                      ),
                      onTap: () => _addInvite({
                        'email': _searchController.text.trim(),
                      }),
                    ),
                  ],
                  if (widget.isTrainer && _selectedInvites.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Text(
                      'Destinatarios seleccionados',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    ..._selectedInvites.map(_selectedInviteTile),
                    const SizedBox(height: 8),
                    FilledButton.icon(
                      onPressed: _sendingInvites ? null : _sendInvitations,
                      icon: _sendingInvites
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.email_outlined),
                      label: Text(
                        _sendingInvites ? 'Enviando...' : 'Enviar invitaciones',
                      ),
                    ),
                  ],
                  if (_error != null) ...[
                    const SizedBox(height: 8),
                    Text(
                      _error!,
                      style: TextStyle(color: Theme.of(context).colorScheme.error),
                    ),
                  ],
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

  Widget _searchResultTile(Map<String, dynamic> athlete) {
    final selected = _selectedInvites.any(
      (item) => item['athlete_id'] == athlete['id'],
    );
    return ListTile(
      leading: const CircleAvatar(child: Icon(Icons.person_outline)),
      title: Text('${athlete['first_name']} ${athlete['last_name']}'),
      trailing: Icon(selected ? Icons.check_circle : Icons.add_circle_outline),
      onTap: selected
          ? null
          : () => _addInvite({'athlete_id': athlete['id'], ...athlete}),
    );
  }

  Widget _selectedInviteTile(Map<String, dynamic> invite) {
    final name = invite['first_name'] == null
        ? invite['email'] as String
        : '${invite['first_name']} ${invite['last_name']}';
    return ListTile(
      dense: true,
      title: Text(name),
      trailing: IconButton(
        tooltip: 'Quitar destinatario',
        onPressed: _sendingInvites
            ? null
            : () => setState(() => _selectedInvites.remove(invite)),
        icon: const Icon(Icons.close),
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
