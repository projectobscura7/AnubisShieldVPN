import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Manages auto-connect behavior on desktop platforms.
///
/// - Registers app for system startup (Windows registry).
/// - Listens for network changes and triggers reconnect.
/// - Persists auto-connect preference.
class DesktopAutoConnectService {
  DesktopAutoConnectService._();
  static final DesktopAutoConnectService instance = DesktopAutoConnectService._();

  static const _autoConnectKey = 'desktop_auto_connect';
  static const _startupTaskName = 'AnubisShieldVPN';

  bool _enabled = false;
  StreamSubscription? _networkSubscription;
  VoidCallback? _onReconnect;

  bool get isEnabled => _enabled;

  /// Enable auto-connect: persist preference, register startup, watch network.
  Future<void> enable({VoidCallback? onReconnect}) async {
    _enabled = true;
    _onReconnect = onReconnect;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_autoConnectKey, true);

    if (Platform.isWindows) {
      await _registerStartup();
      _watchNetworkChanges();
    }

    debugPrint('[DesktopAutoConnect] Enabled');
  }

  /// Disable auto-connect: clear preference, unregister startup, stop watching.
  Future<void> disable() async {
    _enabled = false;
    _onReconnect = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool(_autoConnectKey, false);

    if (Platform.isWindows) {
      await _unregisterStartup();
      _networkSubscription?.cancel();
      _networkSubscription = null;
    }

    debugPrint('[DesktopAutoConnect] Disabled');
  }

  /// Load persisted auto-connect preference.
  Future<bool> loadPreference() async {
    final prefs = await SharedPreferences.getInstance();
    _enabled = prefs.getBool(_autoConnectKey) ?? false;
    return _enabled;
  }

  /// Register app in Windows startup via registry Run key.
  Future<void> _registerStartup() async {
    try {
      final exePath = Platform.resolvedExecutable;
      await Process.run('reg', [
        'add',
        r'HKCU\Software\Microsoft\Windows\CurrentVersion\Run',
        '/v',
        _startupTaskName,
        '/t',
        'REG_SZ',
        '/d',
        exePath,
        '/f',
      ]);
    } on ProcessException {
      // Non-admin or registry access denied — graceful degradation
      debugPrint('[DesktopAutoConnect] Could not register startup entry');
    }
  }

  Future<void> _unregisterStartup() async {
    try {
      await Process.run('reg', [
        'delete',
        r'HKCU\Software\Microsoft\Windows\CurrentVersion\Run',
        '/v',
        _startupTaskName,
        '/f',
      ]);
    } on ProcessException {
      // ignore
    }
  }

  /// Watch for network connectivity changes via periodic ping check.
  ///
  /// A proper implementation would use Windows Network List Manager
  /// COM events, but this provides a reasonable cross-platform fallback.
  void _watchNetworkChanges() {
    _networkSubscription?.cancel();
    _networkSubscription = Stream.periodic(
      const Duration(seconds: 15),
    ).listen((_) async {
      try {
        final result = await InternetAddress.lookup('anubisshield.vpn');
        if (result.isNotEmpty && result[0].rawAddress.isNotEmpty) {
          // Network is available — trigger reconnect if not connected
          _onReconnect?.call();
        }
      } on SocketException {
        // Network down — nothing to do
      }
    });
  }

  /// Dispose resources.
  void dispose() {
    _networkSubscription?.cancel();
    _networkSubscription = null;
  }
}
