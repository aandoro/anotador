import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../../../core/constants/app_colors.dart';
import '../../../../core/network/api_client.dart';
import '../../data/datasources/sponsor_remote_data_source.dart';
import '../widgets/sponsor_card.dart';
import '../../../auth/presentation/providers/auth_provider.dart';
import '../../../trainer/data/datasources/trainer_remote_datasource.dart';
import '../../../trainer/domain/entities/trainer_entities.dart';
import '../../../trainer/presentation/screens/trainer_athletes_screen.dart';

class DashboardScreen extends StatefulWidget {
  final TrainerRemoteDataSource? trainerDataSource;

  const DashboardScreen({super.key, this.trainerDataSource});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen> {
  List<TrainerRelationship> _athletes = [];
  String? _athletesError;

  TrainerRemoteDataSource _trainerDataSource() =>
      widget.trainerDataSource ??
      TrainerRemoteDataSourceImpl(apiClient: context.read<ApiClient>());

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _loadAthletes());
  }

  Future<void> _loadAthletes() async {
    if (!mounted) return;
    // Solo los entrenadores tienen atletas vinculados: evita un request
    // innecesario (y un 403) para los atletas.
    if (context.read<AuthProvider>().currentUser?.isTrainer != true) return;
    try {
      final result = await _trainerDataSource().listRelationships();
      if (mounted) {
        setState(() {
          _athletes = result;
          _athletesError = null;
        });
      }
    } catch (error) {
      if (mounted) setState(() => _athletesError = error.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = context.watch<AuthProvider>().currentUser;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Inicio'),
        centerTitle: false,
      ),
      body: SafeArea(
        child: RefreshIndicator(
          onRefresh: _loadAthletes,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(20.0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '¡Hola, ${user?.firstName ?? 'Usuario'}!',
                  style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                        color: AppColors.textPrimary,
                      ),
                ),
                const SizedBox(height: 6),
                Text(
                  user?.isTrainer == true
                      ? 'Gestiona la relación con tus atletas desde la sección Atletas.'
                      : 'Bienvenido a tu espacio de entrenamiento.',
                  style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                        color: AppColors.textSecondary,
                      ),
                ),
                if (user?.isTrainer == true) ...[
                  const SizedBox(height: 18),
                  Card(
                    child: ListTile(
                      leading: const Icon(Icons.key_outlined, color: AppColors.primary),
                      title: const Text('Tu código de entrenador'),
                      subtitle: SelectableText(
                        user?.coachCode ?? 'Código no disponible',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                    ),
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Atletas vinculados (${_athletes.length})',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  if (_athletesError != null)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 8),
                      child: Text(
                        'No se pudieron cargar los atletas: $_athletesError',
                        style: TextStyle(color: Theme.of(context).colorScheme.error),
                      ),
                    ),
                  if (_athletesError == null && _athletes.isEmpty)
                    const Padding(
                      padding: EdgeInsets.symmetric(vertical: 8),
                      child: Text('Comparte tu código para vincular atletas.'),
                    )
                  else
                    ..._athletes.map((athlete) {
                      final relationshipId = athlete.relationshipId;
                      return ListTile(
                        leading: const CircleAvatar(child: Icon(Icons.person_outline)),
                        title: Text(athlete.fullName),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: relationshipId != null
                            ? () => Navigator.of(context).push(
                                  MaterialPageRoute(
                                    builder: (_) => AthleteDetailScreen(
                                      athleteId: athlete.id,
                                      relationshipId: relationshipId,
                                    ),
                                  ),
                                )
                            : null,
                      );
                    }),
                ],
                const SizedBox(height: 24),
                Card(
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                  child: Padding(
                    padding: const EdgeInsets.all(20.0),
                    child: Row(
                      children: [
                        const Icon(Icons.info_outline, color: AppColors.primary, size: 32),
                        const SizedBox(width: 16),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'Panel en construcción',
                                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                      fontWeight: FontWeight.bold,
                                    ),
                              ),
                              const SizedBox(height: 4),
                              Text(
                                'Próximamente podrás ver estadísticas detalladas de tus atletas y entrenamientos.',
                                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                                      color: AppColors.textSecondary,
                                    ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                SponsorCardLoader(
                  dataSource: context.read<SponsorRemoteDataSource>(),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
