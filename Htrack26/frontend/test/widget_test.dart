import 'package:flutter_test/flutter_test.dart';
import 'package:htrack26/app.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('The login page offers admin sign-in', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(const Htrack26App());
    await tester.pumpAndSettle();

    expect(find.text('Htrack26'), findsOneWidget);
    expect(find.text('Patient'), findsOneWidget);
    expect(find.text('Doctor'), findsOneWidget);
    expect(find.text('Register'), findsOneWidget);
    await tester.tap(find.text('Admin'));
    await tester.pumpAndSettle();

    expect(find.text('Email address'), findsOneWidget);
    expect(find.text('Register'), findsNothing);
  });
}
