class AccountProfile {
  AccountProfile({
    required this.userId,
    required this.email,
    required this.isActive,
  });

  final String userId;
  final String email;
  final bool isActive;

  factory AccountProfile.fromJson(Map<String, dynamic> json) {
    return AccountProfile(
      userId: json['user_id'] as String,
      email: json['email'] as String,
      isActive: json['is_active'] as bool,
    );
  }
}