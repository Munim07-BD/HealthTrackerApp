import 'package:flutter_test/flutter_test.dart';
import 'package:htrack26/app.dart';
import 'package:shared_preferences/shared_preferences.dart';

void main() {
  testWidgets('The login page stacks roles and offers admin registration', (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(const Htrack26App());
    await tester.pumpAndSettle();

    expect(find.text('Htrack26'), findsOneWidget);
    expect(find.text('Patient'), findsOneWidget);
    expect(find.text('Doctor'), findsOneWidget);
    expect(tester.getCenter(find.text('Patient')).dy,
        lessThan(tester.getCenter(find.text('Doctor')).dy));
    expect(tester.getCenter(find.text('Doctor')).dy,
        lessThan(tester.getCenter(find.text('Admin')).dy));
    expect(find.text('Register'), findsOneWidget);
    await tester.tap(find.text('Admin'));
    await tester.pumpAndSettle();

    expect(find.text('Email address'), findsOneWidget);
    await tester.ensureVisible(find.text('Register'));
    await tester.tap(find.text('Register'));
    await tester.pumpAndSettle();

    expect(find.text('Full name'), findsOneWidget);
    expect(find.text('Admin registration code'), findsNothing);
  });
}
