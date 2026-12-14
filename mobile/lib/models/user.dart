/// Mirrors `User` in frontend/src/lib/types.ts.
class User {
  final String id;
  final String email;
  final String firstName;
  final String lastName;
  final bool isVerified;
  final String riskProfile;
  final List<String> alertChannels;
  final String? defaultExchange;
  final String createdAt;

  /// 'free' (markets, Selector) or 'investor' (adds the Optimizer and Adviser).
  final String plan;
  final String? planExpiresAt;

  /// What this account may open, as the server decides it (admins: everything).
  final Map<String, bool> features;

  const User({
    required this.id,
    required this.email,
    required this.firstName,
    required this.lastName,
    required this.isVerified,
    required this.riskProfile,
    required this.alertChannels,
    required this.defaultExchange,
    required this.createdAt,
    this.plan = 'investor',
    this.planExpiresAt,
    this.features = const {},
  });

  /// Servers from before plans existed send no features: treat everything as open.
  bool can(String feature) => features[feature] ?? true;

  String get fullName => '$firstName $lastName'.trim();

  String get initials {
    final first = firstName.isNotEmpty ? firstName[0] : '';
    final last = lastName.isNotEmpty ? lastName[0] : '';
    return (first + last).toUpperCase();
  }

  factory User.fromJson(Map<String, dynamic> json) => User(
    id: json['id'].toString(),
    email: json['email'] as String,
    firstName: json['first_name'] as String? ?? '',
    lastName: json['last_name'] as String? ?? '',
    isVerified: json['is_verified'] as bool? ?? false,
    riskProfile: json['risk_profile'] as String? ?? 'moderate',
    alertChannels: (json['alert_channels'] as List<dynamic>? ?? const ['in_app']).cast<String>(),
    defaultExchange: json['default_exchange'] as String?,
    createdAt: json['created_at'] as String? ?? '',
    plan: json['plan'] as String? ?? 'investor',
    planExpiresAt: json['plan_expires_at'] as String?,
    features: {
      for (final entry in (json['features'] as Map<String, dynamic>? ?? const {}).entries)
        if (entry.value is bool) entry.key: entry.value as bool,
    },
  );
}
