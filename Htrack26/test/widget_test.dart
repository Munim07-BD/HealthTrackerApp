import 'package:flutter_test/flutter_test.dart';
import 'package:htrack26/main.dart';

void main() {
  testWidgets('Htrack26 app loads', (WidgetTester tester) async {
    await tester.pumpWidget(const Htrack26App());

    expect(find.text('Htrack26'), findsWidgets);
    expect(find.text('Welcome to Htrack26'), findsOneWidget);
  });
}
