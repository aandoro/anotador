import '../../domain/entities/sponsor.dart';

class SponsorModel extends Sponsor {
  const SponsorModel({
    required super.id,
    required super.name,
    super.tagline,
    required super.imageUrl,
    required super.targetUrl,
    super.isActive,
    super.clickCount,
    super.createdAt,
  });

  factory SponsorModel.fromJson(Map<String, dynamic> json) {
    return SponsorModel(
      id: json['id'] as String,
      name: json['name'] as String,
      tagline: json['tagline'] as String?,
      imageUrl: json['image_url'] as String,
      targetUrl: json['target_url'] as String,
      isActive: json['is_active'] as bool? ?? true,
      clickCount: (json['click_count'] as num?)?.toInt() ?? 0,
      createdAt: DateTime.tryParse(json['created_at'] as String? ?? ''),
    );
  }
}
