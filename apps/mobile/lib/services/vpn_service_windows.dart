import 'dart:io';

import 'package:flutter/foundation.dart';

import '../models/session_config.dart';
import 'vpn_platform_channel.dart';

/// Manages WireGuard tunnel on Windows.
///
/// Writes config to a temp file and opens it with the WireGuard application.
/// The user clicks Import → Activate in WireGuard. No admin required.
class VpnServiceWindows {
  VpnServiceWindows._();
  static final VpnServiceWindows instance = VpnServiceWindows._();

  bool _tunnelActive = false;
  String _currentEndpoint = '';

  bool get isActive => _tunnelActive;
  String get currentEndpoint => _currentEndpoint;

  Future<void> connect(SessionConfig config) async {
    final conf = _buildWireGuardConfig(config);

    // Save to Documents — user can import into WireGuard when needed
    final name = 'anubis_${config.sessionId.substring(0, 8)}';
    final file = File('${_documentsPath()}\\$name.conf');
    await file.writeAsString(conf);
    _currentEndpoint = config.endpoint;
    debugPrint('[VPN] Config saved: ${file.path}');
    _tunnelActive = true;
  }

  Future<void> disconnect() async {
    _tunnelActive = false;
    _currentEndpoint = '';
  }

  Future<TunnelState> getTunnelState() async {
    return TunnelState(
      mode: _tunnelActive ? 'wireguard' : 'disconnected',
      active: _tunnelActive,
      endpoint: _currentEndpoint,
    );
  }

  String _documentsPath() {
    final home = Platform.environment['USERPROFILE'] ??
        Platform.environment['HOME'] ??
        r'C:\Users\Default';
    return '$home\\Documents';
  }

  String _buildWireGuardConfig(SessionConfig config) {
    return '''
[Interface]
PrivateKey = ${config.clientPrivateKey}
Address = ${config.clientAddress}
DNS = ${config.dns.join(', ')}

[Peer]
PublicKey = ${config.serverPublicKey}
Endpoint = ${config.endpoint}
AllowedIPs = 0.0.0.0/0
PersistentKeepalive = 25
''';
  }
}

class VpnServiceException implements Exception {
  final String message;
  VpnServiceException(this.message);

  @override
  String toString() => message;
}
