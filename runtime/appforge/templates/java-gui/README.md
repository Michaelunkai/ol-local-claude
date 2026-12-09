# __APP_NAME__

Desktop app written in Java 17 Swing. Plain JDK only: `javac` and `jar`, no Gradle, no Maven.

## Layout

- `src/main/java/__APP_PKG_PATH__/Main.java` - window, menu bar, tabs, buttons (Swing only).
- `src/main/java/__APP_PKG_PATH__/Store.java` - task rules and the JSON file (no Swing).
- `src/test/java/__APP_PKG_PATH__/StoreTest.java` - self-run tests (each `test*` method is one test).

Data file: `%APPDATA%\__APP_SLUG__\tasks.json` (or `APP_DATA_DIR\tasks.json` when that variable is set).

## Build and run

    javac -d build\classes -encoding UTF-8 (all .java files)
    jar --create --file build\__APP_SLUG__.jar --main-class __APP_PKG__.Main -C build\classes .
    javaw -jar build\__APP_SLUG__.jar

## How to extend

1. Logic first: add a method to `Store` and a `test...` method to `StoreTest`.
2. Window: add a `JButton` with a real label (for example `"Export"`), wire its listener to the `Store` method, and place it in a panel.
3. Every new button, label, tab or menu item must have visible text. Empty windows are rejected.
4. Keep Swing calls on the event dispatch thread (`SwingUtilities.invokeLater`, as `main` does).
5. Never open a modal dialog at startup and never block the window with `Thread.sleep`.
