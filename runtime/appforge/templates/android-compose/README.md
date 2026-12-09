# __APP_NAME__

Android app written in Kotlin with Jetpack Compose (Material 3). Package: `__APP_PKG__`.

## Layout
- `app/src/main/java/__APP_PKG_PATH__/AppState.kt` - pure logic (counter, items). Unit-tested.
- `app/src/main/java/__APP_PKG_PATH__/MainScreen.kt` - the Compose screen.
- `app/src/main/java/__APP_PKG_PATH__/MainActivity.kt` - the entry activity.
- `app/src/test/java/__APP_PKG_PATH__/AppStateTest.kt` - JVM unit tests.

## Build
    gradlew.bat assembleDebug testDebugUnitTest --console=plain

APK: `app/build/outputs/apk/debug/app-debug.apk`

## How to extend
1. Add state or logic as a new function in `AppState` that returns a new `AppState`.
2. Add a unit test for it in `AppStateTest.kt`.
3. Show it in `MainScreen.kt` as visible `Text`, and give buttons a `testTag`.
