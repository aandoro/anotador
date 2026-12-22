import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:supabase_flutter/supabase_flutter.dart';
import 'core/network/api_client.dart';
import 'core/constants/supabase_config.dart';
import 'core/constants/app_colors.dart';
import 'core/theme/app_theme.dart';
import 'core/utils/browser_url_cleaner.dart';
import 'core/utils/url_sanitizer.dart';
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
          create: (_) => RecordsProvider(
            exerciseDataSource: exerciseDataSource,
            recordDataSource: personalRecordDataSource,
          ),
        ),
        ChangeNotifierProvider(
          create: (context) {
            final recordsProvider = context.read<RecordsProvider>();
            final authProvider = AuthProvider(
              repository: authRepository,
              onSessionCleared: recordsProvider.clear,
            );
            authRepository.onSessionExpired = authProvider.handleSessionExpired;
            return authProvider;
          },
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
  final Uri? initialUri;

  const AuthWrapper({super.key, this.initialUri});

  @override
  State<AuthWrapper> createState() => _AuthWrapperState();
}

class _AuthWrapperState extends State<AuthWrapper> {
  bool _inviteSetupComplete = false;
  late final Uri _callbackUri;
  late bool _recoveryFlow;
  String? _recoveryErrorMessage;
  late bool _newInviteFlow;

  @override
  void initState() {
    super.initState();
    _callbackUri = widget.initialUri ?? Uri.base;
    final fragment = tryParseUrlFragment(_callbackUri.fragment);
    _recoveryFlow = _callbackUri.path.endsWith('/reset-password') ||
        _callbackUri.queryParameters['auth_flow'] == 'recovery' ||
        fragment['type'] == 'recovery';
    _recoveryErrorMessage = recoveryLinkErrorMessage(_callbackUri);
    _newInviteFlow =
        _callbackUri.queryParameters['relationship_flow'] == 'invite' &&
            fragment['type'] == 'invite';

    WidgetsBinding.instance.addPostFrameCallback((_) async {
      if (!mounted) return;
      final auth = context.read<AuthProvider>();
      if (auth.status == AuthStatus.initial) {
        await auth.checkAuthStatus(authCallbackUri: _callbackUri);
      }
      BrowserUrlCleaner.scrubCurrentUrl(currentUri: _callbackUri);
    });
  }

  void _returnToLoginFromRecovery() {
    setState(() {
      _recoveryFlow = false;
      _recoveryErrorMessage = null;
    });
    BrowserUrlCleaner.scrubCurrentUrl(
      currentUri: _callbackUri,
      removeFlowParams: true,
    );
    Navigator.of(context).pushReplacementNamed('/login');
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthProvider>();
    final status = auth.status;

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

    if (_recoveryFlow && _recoveryErrorMessage != null) {
      return ForgotPasswordScreen(
        recoveryErrorMessage: _recoveryErrorMessage,
        onReturnToLogin: _returnToLoginFromRecovery,
      );
    }

    if (status == AuthStatus.authenticated) {
      if (_recoveryFlow) {
        return const ResetPasswordScreen(sessionRecovery: true);
      }
      if (_newInviteFlow && !_inviteSetupComplete) {
        return CompleteInviteScreen(
          onCompleted: () {
            setState(() {
              _inviteSetupComplete = true;
              _newInviteFlow = false;
            });
            BrowserUrlCleaner.scrubCurrentUrl(
              currentUri: _callbackUri,
              removeFlowParams: true,
            );
          },
        );
      }
      return const AppShell();
    }

    if (_recoveryFlow) {
      return ForgotPasswordScreen(
        recoveryErrorMessage:
            'No pudimos validar el enlace. Puede haber vencido o ya haber sido utilizado. Solicita uno nuevo.',
        onReturnToLogin: _returnToLoginFromRecovery,
      );
    }

    return const LoginScreen();
  }
}