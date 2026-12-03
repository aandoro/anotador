import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'core/network/api_client.dart';
import 'core/constants/supabase_config.dart';
import 'core/constants/app_colors.dart';
import 'core/theme/app_theme.dart';
import 'features/auth/data/datasources/auth_local_datasource.dart';
import 'features/auth/data/datasources/auth_remote_datasource.dart';
import 'features/auth/data/repositories/auth_repository.dart';
import 'features/auth/presentation/providers/auth_provider.dart';
import 'features/auth/presentation/screens/complete_invite_screen.dart';
import 'features/auth/presentation/screens/forgot_password_screen.dart';
import 'features/auth/presentation/screens/login_screen.dart';
import 'features/auth/presentation/screens/reset_password_screen.dart';
import 'features/auth/presentation/utils/recovery_link_error.dart';
import 'features/records/data/datasources/exercise_remote_datasource.dart';
import 'features/records/data/datasources/personal_record_remote_datasource.dart';
import 'features/dashboard/data/datasources/sponsor_remote_data_source.dart';
import 'features/records/presentation/providers/records_provider.dart';
import 'core/layout/app_shell.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  SupabaseClient? supabaseClient;
  if (SupabaseConfig.isConfigured) {
    await Supabase.initialize(
      url: SupabaseConfig.url,
      anonKey: SupabaseConfig.anonKey,
    );
    supabaseClient = Supabase.instance.client;
  }

  final apiClient = ApiClient();
  final authRepository = AuthRepository(
    remoteDataSource: AuthRemoteDataSourceImpl(apiClient: apiClient),
    localDataSource: AuthLocalDataSourceImpl(),
    apiClient: apiClient,
    supabaseClient: supabaseClient,
  );
  final exerciseDataSource = ExerciseRemoteDataSourceImpl(apiClient: apiClient);
  final personalRecordDataSource = PersonalRecordRemoteDataSourceImpl(apiClient: apiClient);
  final sponsorDataSource = SponsorRemoteDataSourceImpl(apiClient: apiClient);

  runApp(
    MultiProvider(
      providers: [
        Provider<ApiClient>.value(value: apiClient),
        Provider<SponsorRemoteDataSource>.value(value: sponsorDataSource),
        ChangeNotifierProvider(
          create: (_) => AuthProvider(repository: authRepository),
        ),
        ChangeNotifierProvider(
          create: (_) => RecordsProvider(
            exerciseDataSource: exerciseDataSource,
            recordDataSource: personalRecordDataSource,
          ),
        ),
      ],
      child: const ForgiaLabApp(),
    ),
  );
}

class ForgiaLabApp extends StatelessWidget {
  const ForgiaLabApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'ForgiaLab',
      debugShowCheckedModeBanner: false,
      theme: AppTheme.darkTheme,
      home: const AuthWrapper(),
      routes: {
        '/login': (_) => const AuthWrapper(),
        '/dashboard': (_) => const AuthWrapper(),
        '/records': (_) => const AuthWrapper(),
        '/profile': (_) => const AuthWrapper(),
      },
      onUnknownRoute: (settings) => MaterialPageRoute(
        builder: (_) => const AuthWrapper(),
      ),
    );
  }
}

class AuthWrapper extends StatefulWidget {
  const AuthWrapper({super.key});

  @override
  State<AuthWrapper> createState() => _AuthWrapperState();
}

class _AuthWrapperState extends State<AuthWrapper> {
  bool _inviteSetupComplete = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final auth = context.read<AuthProvider>();
      if (auth.status == AuthStatus.initial) {
        auth.checkAuthStatus(authCallbackUri: Uri.base);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final status = auth.status;
    final uri = Uri.base;
    final fragment = uri.fragment.isEmpty
        ? <String, String>{}
        : Uri.splitQueryString(uri.fragment);
    final recoveryFlow = uri.path.endsWith('/reset-password') ||
        uri.queryParameters['auth_flow'] == 'recovery' ||
        fragment['type'] == 'recovery';
    final recoveryErrorMessage = recoveryLinkErrorMessage(uri);
    final newInviteFlow = uri.queryParameters['relationship_flow'] == 'invite' &&
        fragment['type'] == 'invite';

    if (status == AuthStatus.initial || status == AuthStatus.authenticating) {
      return const Scaffold(
        body: Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              CircularProgressIndicator(),
              SizedBox(height: 16),
              Text(
                'Iniciando ForgiaLab...',
                style: TextStyle(color: AppColors.textSecondary),
              ),
            ],
          ),
        ),
      );
    }

    if (recoveryFlow && recoveryErrorMessage != null) {
      return ForgotPasswordScreen(
        recoveryErrorMessage: recoveryErrorMessage,
        onReturnToLogin: () {
          Navigator.of(context).pushReplacementNamed('/login');
        },
      );
    }

    if (status == AuthStatus.authenticated) {
      if (recoveryFlow) {
        return const ResetPasswordScreen(sessionRecovery: true);
      }
      if (newInviteFlow && !_inviteSetupComplete) {
        return CompleteInviteScreen(
          onCompleted: () => setState(() => _inviteSetupComplete = true),
        );
      }
      return const AppShell();
    }

    if (recoveryFlow) {
      return ForgotPasswordScreen(
        recoveryErrorMessage:
            'No pudimos validar el enlace. Puede haber vencido o ya haber sido utilizado. Solicita uno nuevo.',
        onReturnToLogin: () {
          Navigator.of(context).pushReplacementNamed('/login');
        },
      );
    }

    return const LoginScreen();
  }
}