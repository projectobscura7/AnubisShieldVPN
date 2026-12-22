import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// Controls the system tray icon and menu on desktop platforms.
///
/// Communicates with native tray implementation via MethodChannel.
/// On platforms without native tray support, the main window serves
/// as the control center.
class SystemTrayManager {
  SystemTrayManager._();
  static final SystemTrayManager instance = SystemTrayManager._();

  static const MethodChannel _channel = MethodChannel('anubis/tray');

  bool _initialized = false;
  VoidCallback? _onConnect;
  VoidCallback? _onDisconnect;
  VoidCallback? _onQuit;

  /// Initialize the system tray with menu items.
  Future<void> init({
    required VoidCallback onConnect,
    required VoidCallback onDisconnect,
    required VoidCallback onQuit,
  }) async {
    if (_initialized) return;

    _onConnect = onConnect;
    _onDisconnect = onDisconnect;
    _onQuit = onQuit;

    _channel.setMethodCallHandler(_handleMethodCall);

    try {
      await _channel.invokeMethod<void>('initTray');
      _initialized = true;
      debugPrint('[SystemTray] Initialized');
    } on MissingPluginException {
      debugPrint('[SystemTray] No native tray implementation — using window mode');
    }
  }

  /// Update tray tooltip and icon based on connection state.
  Future<void> updateState({
    required bool connected,
    required String endpoint,
  }) async {
    try {
      await _channel.invokeMethod<void>('updateTray', {
        'connected': connected,
        'endpoint': endpoint,
      });
    } on MissingPluginException {
      // No tray — window handles status display
    }
  }

  /// Show a balloon notification.
  Future<void> showNotification(String title, String body) async {
    try {
      await _channel.invokeMethod<void>('notify', {
        'title': title,
        'body': body,
      });
    } on MissingPluginException {
      debugPrint('[SystemTray] Notification: $title — $body');
    }
  }

  /// Remove tray icon and clean up.
  Future<void> dispose() async {
    try {
      await _channel.invokeMethod<void>('removeTray');
    } on MissingPluginException {
      // ignore
    }
    _initialized = false;
  }

  Future<dynamic> _handleMethodCall(MethodCall call) async {
    switch (call.method) {
      case 'onConnect':
        _onConnect?.call();
      case 'onDisconnect':
        _onDisconnect?.call();
      case 'onQuit':
        _onQuit?.call();
    }
  }
}
