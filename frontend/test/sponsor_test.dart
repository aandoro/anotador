import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/features/dashboard/data/datasources/sponsor_remote_data_source.dart';
import 'package:forgialab_app/features/dashboard/data/models/sponsor_model.dart';
import 'package:forgialab_app/features/dashboard/domain/entities/sponsor.dart';
import 'package:forgialab_app/features/dashboard/presentation/widgets/sponsor_card.dart';

const sponsorJson = {
  'id': 'f34d2f3e-83d6-4dda-a3d3-37a2ce70be51',
  'name': 'Marca aliada',
  'tagline': 'Suplementación oficial',
  'image_url': 'https://example.com/logo.png',
  'target_url': 'https://example.com/',
  'is_active': true,
  'click_count': 3,
  'created_at': '2026-01-01T00:00:00Z',
};

class FakeSponsorRemoteDataSource implements SponsorRemoteDataSource {
  final Sponsor? sponsor;
  final Object? error;

  FakeSponsorRemoteDataSource({this.sponsor, this.error});

  @override
  Future<Sponsor?> fetchActiveSponsor() {
    if (error != null) return Future.error(error!);
    return Future.value(sponsor);
  }

  @override
  Future<void> registerClick(String sponsorId) async {}
}

void main() {
  test('SponsorModel parses backend response fields', () {
    final sponsor = SponsorModel.fromJson(sponsorJson);

    expect(sponsor.id, sponsorJson['id']);
    expect(sponsor.name, 'Marca aliada');
    expect(sponsor.tagline, 'Suplementación oficial');
    expect(sponsor.imageUrl, 'https://example.com/logo.png');
    expect(sponsor.targetUrl, 'https://example.com/');
    expect(sponsor.clickCount, 3);
    expect(sponsor.createdAt, DateTime.utc(2026, 1, 1));
  });

  test('remote data source supports no active sponsor and registers clicks', () async {
    final requests = <http.Request>[];
    final client = ApiClient(
      client: MockClient((request) async {
        requests.add(request);
        if (request.url.path.endsWith('/active')) {
          return http.Response('null', 200);
        }
        return http.Response('', 204);
      }),
    );
    final dataSource = SponsorRemoteDataSourceImpl(apiClient: client);
    final sponsorId = sponsorJson['id']! as String;

    expect(await dataSource.fetchActiveSponsor(), isNull);
    await dataSource.registerClick(sponsorId);

    expect(requests, hasLength(2));
    expect(requests.first.method, 'GET');
    expect(requests.last.method, 'POST');
    expect(requests.last.url.path, endsWith('/sponsors/$sponsorId/click'));
    client.close();
  });

  testWidgets('sponsor loader renders nothing for missing sponsor or request failure',
      (tester) async {
    for (final dataSource in [
      FakeSponsorRemoteDataSource(),
      FakeSponsorRemoteDataSource(error: Exception('offline')),
    ]) {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(body: SponsorCardLoader(dataSource: dataSource)),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byType(SponsorCard), findsNothing);
      expect(find.text('Marca aliada'), findsNothing);
    }
  });
}
