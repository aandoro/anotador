import '../../domain/entities/user.dart';

class UserModel extends User {
  const UserModel({
    required super.id,
    required super.email,
    required super.firstName,
    required super.lastName,
    required super.role,
    super.profileImageUrl,
    super.coachCode,
  });

  factory UserModel.fromJson(Map<String, dynamic> json) {
    return UserModel(
      id: json['id'] as String? ?? '',
      email: json['email'] as String? ?? '',
      firstName: json['first_name'] as String? ?? '',
      lastName: json['last_name'] as String? ?? '',
      role: json['role'] as String? ?? 'athlete',
      profileImageUrl: json['profile_image_url'] as String?,
      coachCode: json['coach_code'] as String?,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'email': email,
      'first_name': firstName,
      'last_name': lastName,
      'role': role,
      'profile_image_url': profileImageUrl,
      'coach_code': coachCode,
    };
  }

  UserModel copyWith({
    String? firstName,
    String? lastName,
    String? profileImageUrl,
  }) {
    return UserModel(
      id: id,
      email: email,
      firstName: firstName ?? this.firstName,
      lastName: lastName ?? this.lastName,
      role: role,
      profileImageUrl: profileImageUrl ?? this.profileImageUrl,
      coachCode: coachCode,
    );
  }
}