import 'dart:io' show Platform;

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'dart:developer' as developer;

import 'screens/auth_screen.dart';
import 'screens/home_screen.dart';
import 'screens/onboarding_screen.dart';
import 'services/api_client.dart';
import 'services/auth_token_store.dart';
import 'services/desktop_auto_connect.dart';
import 'services/device_identity_store.dart';
import 'services/mac_randomization.dart';
import 'services/vpn_platform_channel.dart';
import 'state/vpn_controller.dart';
import 'theme/anubis_theme.dart';

const _onboardingCompletedKey = 'onboarding_completed';
const _authCompletedKey = 'auth_completed';
// For local development, hardcode localhost; for production, use dart-define parameter
const _apiBaseUrl = 'http://127.0.0.1:8000';
const _apiCertPinsRaw = String.fromEnvironment('API_CERT_SHA256_PINS', defaultValue: '');

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  developer.log('[DEBUG] API_BASE_URL: $_apiBaseUrl');
  developer.log('[DEBUG] API_CERT_SHA256_PINS: $_apiCertPinsRaw');

  final deviceIdentityStore = DeviceIdentityStore();
  final deviceId = await deviceIdentityStore.getOrCreateDeviceId();
  final prefs = await SharedPreferences.getInstance();
  final authTokenStore = AuthTokenStore();
  final hasCompletedOnboarding = prefs.getBool(_onboardingCompletedKey) ?? false;
  final apiClient = ApiClient(
    baseUrl: _apiBaseUrl,
    certificatePins: _parseCertificatePins(_apiCertPinsRaw),
  );
  final authCompletedPref = prefs.getBool(_authCompletedKey) ?? false;
  final storedAuthToken = await authTokenStore.migrateFromSharedPreferences();
  final storedRefreshToken = await authTokenStore.readRefreshToken();
  final hasStoredAuthToken = storedAuthToken != null && storedAuthToken.isNotEmpty;

  if (hasStoredAuthToken) {
    apiClient.setAuthToken(storedAuthToken);
    apiClient.setRefreshToken(storedRefreshToken);
  } else if (authCompletedPref) {
    await prefs.setBool(_authCompletedKey, false);
  }
  final hasCompletedAuth = authCompletedPref && hasStoredAuthToken;

  final vpnPlatformChannel = VpnPlatformChannel();
  final bool isDesktop = Platform.isWindows || Platform.isMacOS;

  // Desktop-specific initialisation
  if (isDesktop) {
    final autoConnect = DesktopAutoConnectService.instance;
    final macRandom = MacRandomizationService.instance;

    // Apply MAC randomization on startup if previously enabled
    final wasRandomized = prefs.getBool('mac_randomized') ?? false;
    if (wasRandomized) {
      try {
        await macRandom.randomize();
      } catch (e) {
        developer.log('[MAC] Startup randomization failed: $e');
      }
    }

    // Load auto-connect preference
    await autoConnect.loadPreference();
  }

  runApp(
    ChangeNotifierProvider<VpnController>(
      create: (_) => VpnController(
        apiClient: apiClient,
        vpnPlatformChannel: vpnPlatformChannel,
        deviceId: deviceId,
        isDesktop: isDesktop,
      ),
      child: AnubisApp(
        apiClient: apiClient,
        authTokenStore: authTokenStore,
        initialHasCompletedOnboarding: hasCompletedOnboarding,
        initialHasCompletedAuth: hasCompletedAuth,
        isDesktop: isDesktop,
      ),
    ),
  );
}

Set<String> _parseCertificatePins(String raw) {
  return raw
      .split(',')
      .map((value) => value.trim())
      .where((value) => value.isNotEmpty)
      .toSet();
}

class AnubisApp extends StatefulWidget {
  const AnubisApp({
    required this.apiClient,
    required this.authTokenStore,
    required this.initialHasCompletedOnboarding,
    required this.initialHasCompletedAuth,
    this.isDesktop = false,
    super.key,
  });

  final ApiClient apiClient;
  final AuthTokenStore authTokenStore;
  final bool initialHasCompletedOnboarding;
  final bool initialHasCompletedAuth;
  final bool isDesktop;

  @override
  State<AnubisApp> createState() => _AnubisAppState();
}

class _AnubisAppState extends State<AnubisApp> {
  late bool hasCompletedOnboarding;
  late bool hasCompletedAuth;

  @override
  void initState() {
    super.initState();
    hasCompletedOnboarding = widget.initialHasCompletedOnboarding;
    hasCompletedAuth = widget.initialHasCompletedAuth;
    widget.apiClient.setUnauthorizedHandler(() {
      _signOut();
    });
  }

  @override
  void dispose() {
    widget.apiClient.setUnauthorizedHandler(null);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'AnubisShield VPN',
      theme: buildAnubisTheme(),
      builder: (BuildContext context, Widget? child) {
        final mediaQuery = MediaQuery.of(context);
        final constrainedScaler = mediaQuery.textScaler.clamp(
          minScaleFactor: 0.9,
          maxScaleFactor: 1.35,
        );

        return MediaQuery(
          data: mediaQuery.copyWith(textScaler: constrainedScaler),
          child: child ?? const SizedBox.shrink(),
        );
      },
      home: !hasCompletedOnboarding
          ? OnboardingScreen(
              onContinue: () {
                setState(() {
                  hasCompletedOnboarding = true;
                });
                SharedPreferences.getInstance().then(
                  (SharedPreferences prefs) => prefs.setBool(_onboardingCompletedKey, true),
                );
              },
            )
          : !hasCompletedAuth
              ? AuthScreen(
                  onSignIn: (String email, String password) {
                    return widget.apiClient.signIn(email: email, password: password);
                  },
                  onSignUp: (String email, String password) {
                    return widget.apiClient.signUp(email: email, password: password);
                  },
                  onAuthenticatedWithToken: (String token) async {
                    setState(() {
                      hasCompletedAuth = true;
                    });
                    widget.apiClient.setAuthToken(token);
                    final prefs = await SharedPreferences.getInstance();
                    await prefs.setBool(_authCompletedKey, true);
                    await widget.authTokenStore.writeToken(token);
                    final refreshToken = widget.apiClient.refreshToken;
                    if (refreshToken != null && refreshToken.isNotEmpty) {
                      await widget.authTokenStore.writeRefreshToken(refreshToken);
                    }
                  },
                )
              : HomeScreen(
                  onSignOut: _signOut,
                  isDesktop: widget.isDesktop,
                ),
    );
  }

  Future<void> _signOut() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_authCompletedKey, false);
    await widget.apiClient.logout();
    await widget.authTokenStore.deleteAllTokens();
    widget.apiClient.setAuthToken(null);
    widget.apiClient.setRefreshToken(null);
    if (!mounted) {
      return;
    }
    setState(() {
      hasCompletedAuth = false;
    });
  }
}
