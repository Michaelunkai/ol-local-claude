import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:__APP_IDENT__/src/app.dart';

void main() {
  testWidgets('shows the app title and the empty-list message', (tester) async {
    await tester.pumpWidget(const __APP_CLASS__App());
    expect(find.text(kAppTitle), findsOneWidget);
    expect(find.text('No items yet. Add one above.'), findsOneWidget);
    expect(find.text('Items: 0'), findsOneWidget);
  });

  testWidgets('adding an item shows it on screen and updates the counter', (tester) async {
    await tester.pumpWidget(const __APP_CLASS__App());
    await tester.enterText(find.byType(TextField), 'Milk');
    await tester.tap(find.text('Add'));
    await tester.pump();
    expect(find.text('Milk'), findsOneWidget);
    expect(find.text('Items: 1'), findsOneWidget);
    expect(find.text('No items yet. Add one above.'), findsNothing);
  });

  testWidgets('adding a blank item shows a warning', (tester) async {
    await tester.pumpWidget(const __APP_CLASS__App());
    await tester.tap(find.text('Add'));
    await tester.pump();
    expect(find.text('Type a name first'), findsOneWidget);
    expect(find.text('Items: 0'), findsOneWidget);
  });

  testWidgets('Open details navigates to the second screen and back', (tester) async {
    await tester.pumpWidget(const __APP_CLASS__App());
    await tester.tap(find.text('Open details'));
    await tester.pumpAndSettle();
    expect(find.text('Details'), findsOneWidget);
    expect(find.text('Total items: 0'), findsOneWidget);
    await tester.tap(find.text('Back'));
    await tester.pumpAndSettle();
    expect(find.text(kAppTitle), findsOneWidget);
  });

  // appforge smoke: only runs when APPFORGE_TEXTS is set. Writes every visible Text string
  // of the real screen (after adding one item) to that file, so appforge can check demands.
  testWidgets('appforge dumps visible screen texts', (tester) async {
    final out = Platform.environment['APPFORGE_TEXTS'];
    if (out == null || out.isEmpty) {
      return;
    }
    await tester.pumpWidget(const __APP_CLASS__App());
    await tester.enterText(find.byType(TextField), 'Milk');
    await tester.tap(find.text('Add'));
    await tester.pumpAndSettle();
    final texts = tester
        .widgetList<Text>(find.byType(Text))
        .map((t) => t.data ?? '')
        .where((s) => s.isNotEmpty)
        .toList();
    File(out).writeAsStringSync(jsonEncode(texts));
  });
}
