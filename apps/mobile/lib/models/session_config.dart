class SessionConfig {
  SessionConfig({
    required this.sessionId,
    required this.assignedRegion,
    required this.endpoint,
    required this.serverPublicKey,
    required this.clientAddress,
    required this.clientPrivateKey,
    required this.dns,
  });

  final String sessionId;
  final String assignedRegion;
  final String endpoint;
  final String serverPublicKey;
  final String clientAddress;
  final String clientPrivateKey;
  final List<String> dns;

  factory SessionConfig.fromJson(Map<String, dynamic> json) {
    return SessionConfig(
      sessionId: json['session_id'] as String,
      assignedRegion: json['assigned_region'] as String,
      endpoint: json['endpoint'] as String,
      serverPublicKey: json['server_public_key'] as String,
      clientAddress: json['client_address'] as String,
      clientPrivateKey: json['client_private_key'] as String,
      dns: (json['dns'] as List<dynamic>).cast<String>(),
    );
  }
}
