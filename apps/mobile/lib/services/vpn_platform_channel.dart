import 'package:flutter/services.dart';

import '../models/session_config.dart';

class TunnelState {
  TunnelState({required this.mode, required this.active, required this.endpoint});

  final String mode;
  final bool active;
  final String endpoint;
}

class VpnPlatformChannel {
  static const MethodChannel _channel = MethodChannel('anubis/vpn');

  Future<void> connect(SessionConfig config) async {
    await _channel.invokeMethod<void>('connect', <String, dynamic>{
      'session_id': config.sessionId,
      'endpoint': config.endpoint,
      'server_public_key': config.serverPublicKey,
      'client_address': config.clientAddress,
      'dns': config.dns,
    });
  }

  Future<void> disconnect() async {
    await _channel.invokeMethod<void>('disconnect');
  }

  Future<TunnelState> getTunnelState() async {
    final response = await _channel.invokeMethod<Map<dynamic, dynamic>>('getTunnelState');
    final map = response ?? <dynamic, dynamic>{};

    final mode = map['mode'] as String? ?? 'unknown';
    final active = map['active'] as bool? ?? false;
    final endpoint = map['endpoint'] as String? ?? 'n/a';

    return TunnelState(mode: mode, active: active, endpoint: endpoint);
  }
}
