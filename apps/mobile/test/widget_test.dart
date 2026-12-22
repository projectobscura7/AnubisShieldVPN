import 'package:flutter_test/flutter_test.dart';

import 'package:anubis_shield_mobile/main.dart';
import 'package:anubis_shield_mobile/services/api_client.dart';
import 'package:anubis_shield_mobile/services/auth_token_store.dart';

void main() {
  testWidgets('shows onboarding on first launch', (WidgetTester tester) async {
    await tester.pumpWidget(
      AnubisApp(
        apiClient: ApiClient(baseUrl: 'http://127.0.0.1:8000'),
        authTokenStore: AuthTokenStore(),
        initialHasCompletedOnboarding: false,
        initialHasCompletedAuth: false,
      ),
    );

    expect(find.text('AnubisShield VPN'), findsOneWidget);
    expect(find.text('Enter Command Center'), findsOneWidget);
  });

  testWidgets('shows auth screen after onboarding is completed', (WidgetTester tester) async {
    await tester.pumpWidget(
      AnubisApp(
        apiClient: ApiClient(baseUrl: 'http://127.0.0.1:8000'),
        authTokenStore: AuthTokenStore(),
        initialHasCompletedOnboarding: true,
        initialHasCompletedAuth: false,
      ),
    );

    expect(find.text('Welcome to AnubisShield'), findsOneWidget);
    expect(find.text('Create account'), findsOneWidget);
  });
}
