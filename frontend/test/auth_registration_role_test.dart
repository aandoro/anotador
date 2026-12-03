import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:forgialab_app/core/network/api_client.dart';
import 'package:forgialab_app/features/auth/data/datasources/auth_remote_datasource.dart';

void main() {
  test('public registration request does not send a role field', () async {
    late Map<String, dynamic> body;
    final client = ApiClient(
      client: MockClient((request) async {
        body = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(
          jsonEncode({
            'access_token': 'token',
            'user': {
              'id': 'athlete-1',
              'email': 'athlete@example.com',
              'first_name': 'Ari',
              'last_name': 'Athlete',
              'role': 'athlete',
            },
          }),
          201,
          headers: {'content-type': 'application/json'},
        );
      }),
    );
    final dataSource = AuthRemoteDataSourceImpl(apiClient: client);

    await dataSource.register(
      email: 'athlete@example.com',
      password: 'password',
      firstName: 'Ari',
      lastName: 'Athlete',
    );

    expect(body.keys, containsAll(['email', 'password', 'first_name', 'last_name']));
    expect(body.containsKey('role'), isFalse);
    client.close();
  });
}
