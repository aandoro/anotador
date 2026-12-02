class User {
  final String id;
  final String email;
  final String firstName;
  final String lastName;
  final String role; // 'admin' | 'coach' | 'athlete'
  final String? profileImageUrl;
  final String? coachCode;

  const User({
    required this.id,
    required this.email,
    required this.firstName,
    required this.lastName,
    required this.role,
    this.profileImageUrl,
    this.coachCode,
  });

  String get fullName => '$firstName $lastName'.trim();
  bool get isAdmin => role == 'admin';
  bool get isTrainer => role == 'coach';
  bool get isAthlete => role == 'athlete';
}