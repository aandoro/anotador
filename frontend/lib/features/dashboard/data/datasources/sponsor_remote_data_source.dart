import '../../../../core/constants/api_endpoints.dart';
import '../../../../core/network/api_client.dart';
import '../../domain/entities/sponsor.dart';
import '../models/sponsor_model.dart';

abstract class SponsorRemoteDataSource {
  Future<Sponsor?> fetchActiveSponsor();
  Future<void> registerClick(String sponsorId);
}

class SponsorRemoteDataSourceImpl implements SponsorRemoteDataSource {
  final ApiClient apiClient;

  SponsorRemoteDataSourceImpl({required this.apiClient});

  @override
  Future<Sponsor?> fetchActiveSponsor() async {
    final response = await apiClient.get(ApiEndpoints.activeSponsor);
    if (response == null) return null;
    if (response is Map<String, dynamic>) {
      return SponsorModel.fromJson(response);
    }
    throw ApiException('Respuesta inesperada al cargar el sponsor');
  }

  @override
  Future<void> registerClick(String sponsorId) async {
    await apiClient.post(ApiEndpoints.sponsorClick(sponsorId));
  }
}
