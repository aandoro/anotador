class Sponsor {
  final String id;
  final String name;
  final String? tagline;
  final String imageUrl;
  final String targetUrl;
  final bool isActive;
  final int clickCount;
  final DateTime? createdAt;

  const Sponsor({
    required this.id,
    required this.name,
    this.tagline,
    required this.imageUrl,
    required this.targetUrl,
    this.isActive = true,
    this.clickCount = 0,
    this.createdAt,
  });
}
