# __APP_NAME__

Pure Java Android app (XML layouts, AndroidX AppCompat + Material). Package: `__APP_PKG__`.

## Layout
- `app/src/main/java/__APP_PKG_PATH__/MainActivity.java` - screen logic, wires views to ItemStore.
- `app/src/main/java/__APP_PKG_PATH__/ItemStore.java` - pure Java list logic (unit tested).
- `app/src/main/res/layout/activity_main.xml` - the screen.
- `app/src/main/res/values/strings.xml` - user-visible text.
- `app/src/main/AndroidManifest.xml` - declares every Activity.
- `app/src/test/java/__APP_PKG_PATH__/ItemStoreTest.java` - JUnit 4 tests.

## Build and test
    gradlew.bat assembleDebug testDebugUnitTest --console=plain

## How to extend
1. New screen: create `XxxActivity.java` extending `AppCompatActivity`, add its layout in
   `res/layout/activity_xxx.xml`, and declare it in `AndroidManifest.xml` inside `<application>`:
   `<activity android:name=".XxxActivity" android:exported="false" />`.
   Start it from MainActivity with `startActivity(new Intent(this, XxxActivity.class));`.
2. New logic: put it in a plain Java class (no Android imports) and add a JUnit test in `src/test`.
3. New text: add `<string>` entries in `res/values/strings.xml` and reference them with `@string/...`.
4. New dependency: add a line to `app/build.gradle` `dependencies` block with a version that exists.
