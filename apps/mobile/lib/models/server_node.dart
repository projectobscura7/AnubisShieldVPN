class ServerNode {
  ServerNode({
    required this.id,
    required this.name,
    required this.region,
    required this.status,
    required this.endpoint,
    required this.maxSessions,
    required this.activeSessions,
  });

  final String id;
  final String name;
  final String region;
  final String status;
  final String endpoint;
  final int maxSessions;
  final int activeSessions;

  factory ServerNode.fromJson(Map<String, dynamic> json) {
    return ServerNode(
      id: json['id'] as String,
      name: json['name'] as String,
      region: json['region'] as String,
      status: json['status'] as String,
      endpoint: json['endpoint'] as String,
      maxSessions: (json['max_sessions'] as num).toInt(),
      activeSessions: (json['active_sessions'] as num).toInt(),
    );
  }
}