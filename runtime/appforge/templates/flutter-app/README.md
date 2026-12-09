# __APP_NAME__

Flutter app (Material 3) for Android (package `__APP_PKG__`) and Windows.

## Layout
- `lib/main.dart` - entry point, calls `runApp`.
- `lib/src/app.dart` - `MaterialApp`, the home screen (list + add field + counter) and the details screen.
- `lib/src/item_store.dart` - pure logic (no Flutter imports).
- `test/item_store_test.dart` - unit tests for the logic.
- `test/widget_test.dart` - widget tests that assert the visible texts.

## Commands
- `flutter test` - run all tests.
- `flutter build apk --debug` - Android debug APK in `build/app/outputs/flutter-apk/`.

## How to extend
- New screen: create a `StatelessWidget` in `lib/src/app.dart` (or a new file) and open it with
  `Navigator.of(context).push(MaterialPageRoute(builder: (_) => MyScreen()))`.
- New logic: add a class in `lib/src/` with no Flutter imports, then unit-test it in `test/`.
- New visible text: put it in a `Text(...)` widget and add a widget test that calls `find.text(...)`.
