class SupportTicketSummary {
  SupportTicketSummary({
    required this.id,
    required this.category,
    required this.subject,
    required this.status,
    required this.createdAt,
    this.requestId,
    this.appVersion,
    this.deviceId,
    this.sessionId,
  });

  final String id;
  final String category;
  final String subject;
  final String status;
  final DateTime createdAt;
  final String? requestId;
  final String? appVersion;
  final String? deviceId;
  final String? sessionId;

  factory SupportTicketSummary.fromJson(Map<String, dynamic> json) {
    return SupportTicketSummary(
      id: json['id'] as String,
      category: (json['category'] as String? ?? 'connectivity'),
      subject: json['subject'] as String,
      status: json['status'] as String,
      createdAt: DateTime.parse(json['created_at'] as String),
      requestId: json['request_id'] as String?,
      appVersion: json['app_version'] as String?,
      deviceId: json['device_id'] as String?,
      sessionId: json['session_id'] as String?,
    );
  }
}
