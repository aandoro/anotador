import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../features/auth/presentation/providers/auth_provider.dart';
import '../../core/constants/api_endpoints.dart';
import '../../core/network/api_client.dart';
import '../../core/utils/browser_url_cleaner.dart';
import '../../features/dashboard/presentation/screens/dashboard_screen.dart';
import '../../features/profile/presentation/screens/profile_screen.dart';
import '../../features/records/presentation/screens/records_screen.dart';
import '../../features/records/presentation/screens/routine_screen.dart';
import '../../features/trainer/presentation/screens/trainer_athletes_screen.dart';

class AppShell extends StatefulWidget {
  final Uri? initialUri;

  const AppShell({super.key, this.initialUri});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int _selectedIndex = 0;
  bool _handledEmailAction = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _handleEmailAction());
  }

  Future<void> _handleEmailAction() async {
    if (_handledEmailAction) return;
    final uri = widget.initialUri ?? Uri.base;
    final token = uri.queryParameters['relationship_token'];
    final flow = uri.queryParameters['relationship_flow'];
    if (flow != 'unlink' || token == null || token.isEmpty) return;
    _handledEmailAction = true;
    BrowserUrlCleaner.scrubCurrentUrl(
      currentUri: uri,
      removeUnlinkParams: true,
    );
    try {
      await context.read<ApiClient>().post(
        ApiEndpoints.trainerConfirmUnlink,
        body: {'token': token},
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: const Text('Relación finalizada y ambas partes notificadas.'),
          ),
        );
      }
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('No se pudo procesar el enlace: $error')),
        );
      }
    }
  }

  void _onDestinationSelected(int index) {
    if (index == _selectedIndex) return;
    setState(() {
      _selectedIndex = index;
    });
  }

  @override
  Widget build(BuildContext context) {
    final bool isWideScreen = MediaQuery.sizeOf(context).width >= 640;
    final user = context.watch<AuthProvider>().currentUser;
    final isTrainer = user?.isTrainer == true;
    final isAthlete = user?.isAthlete == true;
    final destinations = isTrainer
        ? const [
            (Icons.dashboard_outlined, Icons.dashboard, 'Inicio'),
            (Icons.people_outline, Icons.people, 'Atletas'),
            (Icons.person_outline, Icons.person, 'Perfil'),
          ]
        : isAthlete
            ? const [
                (Icons.dashboard_outlined, Icons.dashboard, 'Inicio'),
                (Icons.fitness_center_outlined, Icons.fitness_center, 'Records'),
                (Icons.view_list_outlined, Icons.view_list, 'Rutina'),
                (Icons.people_outline, Icons.people, 'Entrenador'),
                (Icons.person_outline, Icons.person, 'Perfil'),
              ]
        : const [
            (Icons.dashboard_outlined, Icons.dashboard, 'Inicio'),
            (Icons.fitness_center_outlined, Icons.fitness_center, 'Records'),
            (Icons.person_outline, Icons.person, 'Perfil'),
          ];
    final screens = isTrainer
        ? [
            const DashboardScreen(),
            const TrainerAthletesScreen(),
            const ProfileScreen(),
          ]
        : isAthlete
            ? [
                const DashboardScreen(),
                const RecordsScreen(),
                const RoutineScreen(),
                const TrainerAthletesScreen(isTrainer: false),
                const ProfileScreen(),
              ]
        : const [
            DashboardScreen(),
            RecordsScreen(),
            ProfileScreen(),
          ];
    if (_selectedIndex >= screens.length) _selectedIndex = 0;

    return Scaffold(
      body: Row(
        children: [
          if (isWideScreen) ...[
            NavigationRail(
              selectedIndex: _selectedIndex,
              onDestinationSelected: _onDestinationSelected,
              labelType: NavigationRailLabelType.all,
              destinations: destinations
                  .map((item) => NavigationRailDestination(
                        icon: Icon(item.$1),
                        selectedIcon: Icon(item.$2),
                        label: Text(item.$3),
                      ))
                  .toList(),
            ),
            const VerticalDivider(thickness: 1, width: 1),
          ],
          Expanded(
            child: IndexedStack(
              index: _selectedIndex,
              children: screens,
            ),
          ),
        ],
      ),
      bottomNavigationBar: isWideScreen
          ? null
          : NavigationBar(
              selectedIndex: _selectedIndex,
              onDestinationSelected: _onDestinationSelected,
              destinations: destinations
                  .map((item) => NavigationDestination(
                        icon: Icon(item.$1),
                        selectedIcon: Icon(item.$2),
                        label: item.$3,
                      ))
                  .toList(),
            ),
    );
  }
}
