import 'dart:async';
import 'dart:io' show Platform;
import 'dart:math';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../models/session_config.dart';
import '../services/api_client.dart';
import '../services/vpn_platform_channel.dart';
import '../services/vpn_service_windows.dart';
import '../services/system_tray_manager.dart';

enum ConnectionStateStatus { idle, connecting, connected, error }

class VpnController extends ChangeNotifier {
  VpnController({
    required ApiClient apiClient,
    required VpnPlatformChannel vpnPlatformChannel,
    required String deviceId,
    bool isDesktop = false,
  })
      : _apiClient = apiClient,
        _vpnPlatformChannel = vpnPlatformChannel,
        _deviceId = deviceId,
        _isDesktop = isDesktop;

  final ApiClient _apiClient;
  final VpnPlatformChannel _vpnPlatformChannel;
  final String _deviceId;
  final bool _isDesktop;

  ConnectionStateStatus status = ConnectionStateStatus.idle;
  String selectedRegion = 'de';
  String? lastError;
  String? lastErrorCode;
  int? lastErrorStatusCode;
  String? lastRequestId;
  String? lastErrorSource;
  String tunnelMode = 'unknown';
  bool tunnelActive = false;
  String tunnelEndpoint = 'n/a';
  SessionConfig? currentSession;
  Timer? _tunnelHealthTimer;
  bool _tunnelRecoveryInProgress = false;

  String get generatedDeviceId => _deviceId;
  ApiClient get apiClient => _apiClient;

  Future<void> connect() async {
    status = ConnectionStateStatus.connecting;
    lastError = null;
    lastErrorCode = null;
    lastErrorStatusCode = null;
    lastRequestId = null;
    lastErrorSource = null;
    notifyListeners();

    try {
      final deviceId = generatedDeviceId;
      final platformLabel = Platform.isWindows ? 'windows'
          : Platform.isMacOS ? 'macos'
          : Platform.isAndroid ? 'android'
          : 'ios';

      await _apiClient.registerDevice(
        deviceId: deviceId,
        publicKey: _fakePublicKey(),
        platform: platformLabel,
      );
      final session = await _apiClient.createSession(deviceId: deviceId, region: selectedRegion);

      if (_isDesktop) {
        await VpnServiceWindows.instance.connect(session);
      } else {
        await _vpnPlatformChannel.connect(session);
      }

      final tunnelReady = await _waitForTunnelActivation();
      if (!tunnelReady) {
        throw StateError('VPN interface did not become active. Please retry connection.');
      }

      currentSession = session;
      status = ConnectionStateStatus.connected;
      _startTunnelHealthMonitor();

      // Update system tray on desktop
      if (_isDesktop) {
        SystemTrayManager.instance.updateState(
          connected: true,
          endpoint: session.endpoint,
        );
      }

      notifyListeners();
    } on ApiRequestException catch (error) {
      debugPrint(
        'VPN connect API error: message=${error.message}, status=${error.statusCode}, code=${error.errorCode}, requestId=${error.requestId}',
      );
      status = ConnectionStateStatus.error;
      lastError = error.message;
      lastErrorCode = error.errorCode;
      lastErrorStatusCode = error.statusCode;
      lastRequestId = error.requestId;
      lastErrorSource = error.source;
      notifyListeners();
    } on DioException catch (error) {
      debugPrint(
        'VPN connect DioException: type=${error.type}, message=${error.message}, error=${error.error}',
      );
      status = ConnectionStateStatus.error;
      lastError = _mapDioError(error);
      lastErrorSource = 'api';
      notifyListeners();
    } on PlatformException catch (error) {
      debugPrint(
        'VPN connect PlatformException: code=${error.code}, message=${error.message}, details=${error.details}',
      );
      status = ConnectionStateStatus.error;
      lastError = error.message ?? 'VPN platform integration failed.';
      lastErrorCode = error.code;
      lastErrorSource = 'platform';
      notifyListeners();
    } on StateError catch (error) {
      debugPrint('VPN connect StateError: ${error.message}');
      status = ConnectionStateStatus.error;
      lastError = error.message;
      lastErrorSource = 'app';
      notifyListeners();
    } catch (_) {
      debugPrint('VPN connect unexpected error: $_');
      status = ConnectionStateStatus.error;
      lastError = 'Connection failed unexpectedly. Please try again.';
      lastErrorSource = 'unknown';
      notifyListeners();
    }
  }

  Future<void> disconnect() async {
    try {
      _stopTunnelHealthMonitor();
      if (_isDesktop) {
        await VpnServiceWindows.instance.disconnect();
      } else {
        await _vpnPlatformChannel.disconnect();
      }
      await _refreshTunnelState();

      // Update system tray on desktop
      if (_isDesktop) {
        SystemTrayManager.instance.updateState(
          connected: false,
          endpoint: '',
        );
      }
    } finally {
      currentSession = null;
      status = ConnectionStateStatus.idle;
      notifyListeners();
    }
  }

  Future<void> rebindSession() async {
    if (currentSession == null) {
      throw StateError('No active session to rebind');
    }

    status = ConnectionStateStatus.connecting;
    lastError = null;
    lastErrorCode = null;
    lastErrorStatusCode = null;
    lastRequestId = null;
    lastErrorSource = null;
    notifyListeners();

    try {
      final newSession = await _apiClient.rebindSession(
        sessionId: currentSession!.sessionId,
        region: selectedRegion,
      );
      await _vpnPlatformChannel.connect(newSession);

      final tunnelReady = await _waitForTunnelActivation();
      if (!tunnelReady) {
        throw StateError('VPN interface did not become active after rebind. Please retry connection.');
      }

      currentSession = newSession;
      status = ConnectionStateStatus.connected;
      _startTunnelHealthMonitor();
      notifyListeners();
    } on ApiRequestException catch (error) {
      debugPrint(
        'VPN rebind API error: message=${error.message}, status=${error.statusCode}, code=${error.errorCode}, requestId=${error.requestId}',
      );
      status = ConnectionStateStatus.error;
      lastError = error.message;
      lastErrorCode = error.errorCode;
      lastErrorStatusCode = error.statusCode;
      lastRequestId = error.requestId;
      lastErrorSource = error.source;
      notifyListeners();
    } on DioException catch (error) {
      debugPrint(
        'VPN rebind DioException: type=${error.type}, message=${error.message}, error=${error.error}',
      );
      status = ConnectionStateStatus.error;
      lastError = _mapDioError(error);
      lastErrorSource = 'api';
      notifyListeners();
    } on PlatformException catch (error) {
      debugPrint(
        'VPN rebind PlatformException: code=${error.code}, message=${error.message}, details=${error.details}',
      );
      status = ConnectionStateStatus.error;
      lastError = error.message ?? 'VPN platform integration failed.';
      lastErrorCode = error.code;
      lastErrorSource = 'platform';
      notifyListeners();
    } on StateError catch (error) {
      debugPrint('VPN rebind StateError: ${error.message}');
      status = ConnectionStateStatus.error;
      lastError = error.message;
      lastErrorSource = 'app';
      notifyListeners();
    } catch (_) {
      debugPrint('VPN rebind unexpected error: $_');
      status = ConnectionStateStatus.error;
      lastError = 'Rebind failed unexpectedly. Please try again.';
      lastErrorSource = 'unknown';
      notifyListeners();
    }
  }

  void updateRegion(String value) {
    selectedRegion = value;
    notifyListeners();
  }

  String _fakePublicKey() {
    const chars = 'abcdefghijklmnopqrstuvwxyz0123456789';
    final random = Random();
    final key = List.generate(48, (_) => chars[random.nextInt(chars.length)]).join();
    return 'wg_$key';
  }

  String _mapDioError(DioException error) {
    switch (error.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
        return 'The server took too long to respond. Please try again.';
      case DioExceptionType.connectionError:
        return 'Unable to reach the server. Check your internet connection.';
      case DioExceptionType.badResponse:
        final status = error.response?.statusCode;
        if (status == 404) {
          return 'Device not found on server. Please reconnect.';
        }
        if (status == 429) {
          return 'Too many requests. Please wait a moment and retry.';
        }
        if (status == 503) {
          return 'Service temporarily unavailable. Try again shortly.';
        }
        if (status != null && status >= 500) {
          return 'Server error occurred. Please retry in a moment.';
        }
        return 'Request rejected by server. Please verify settings and retry.';
      case DioExceptionType.badCertificate:
        return 'Secure connection validation failed.';
      case DioExceptionType.cancel:
        return 'Request was cancelled.';
      case DioExceptionType.unknown:
        return 'Unexpected network error. Please try again.';
    }
  }

  Future<void> _refreshTunnelState() async {
    try {
      final TunnelState state;
      if (_isDesktop) {
        state = await VpnServiceWindows.instance.getTunnelState();
      } else {
        state = await _vpnPlatformChannel.getTunnelState();
      }
      tunnelMode = state.mode;
      tunnelActive = state.active;
      tunnelEndpoint = state.endpoint;
    } catch (_) {
      tunnelMode = 'unknown';
      tunnelActive = false;
      tunnelEndpoint = 'n/a';
    }
  }

  void _startTunnelHealthMonitor() {
    _stopTunnelHealthMonitor();
    _tunnelHealthTimer = Timer.periodic(const Duration(seconds: 10), (_) {
      _checkTunnelHealth();
    });
  }

  void _stopTunnelHealthMonitor() {
    _tunnelHealthTimer?.cancel();
    _tunnelHealthTimer = null;
    _tunnelRecoveryInProgress = false;
  }

  Future<void> _checkTunnelHealth() async {
    if (status != ConnectionStateStatus.connected || currentSession == null) {
      return;
    }
    if (_tunnelRecoveryInProgress) {
      return;
    }

    await _refreshTunnelState();
    if (tunnelActive) {
      return;
    }

    _tunnelRecoveryInProgress = true;
    status = ConnectionStateStatus.connecting;
    lastError = null;
    lastErrorCode = null;
    lastErrorStatusCode = null;
    lastRequestId = null;
    lastErrorSource = null;
    notifyListeners();

    try {
      await rebindSession();
    } catch (_) {
      // Rebind already updated user-visible error state.
    } finally {
      _tunnelRecoveryInProgress = false;
    }
  }

  Future<bool> _waitForTunnelActivation() async {
    const maxAttempts = 25;
    for (var attempt = 0; attempt < maxAttempts; attempt++) {
      await _refreshTunnelState();
      if (tunnelActive) {
        return true;
      }
      await Future<void>.delayed(const Duration(milliseconds: 200));
    }
    await _refreshTunnelState();
    return false;
  }
}
