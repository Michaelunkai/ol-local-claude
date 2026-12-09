# __APP_NAME__

Console task list in plain Java 17. No Gradle, no Maven, no external jars.

## Layout

- `src/main/java/__APP_PKG_PATH__/Main.java`  command dispatch only (help, add, list, done)
- `src/main/java/__APP_PKG_PATH__/Store.java` task logic and the text file store
- `src/main/java/__APP_PKG_PATH__/Task.java`  immutable task record and file line format
- `src/test/java/__APP_PKG_PATH__/StoreTest.java` self-contained tests

## Build and run by hand

    javac -d build/classes <all .java files under src/main/java>
    jar --create --file build/__APP_SLUG__.jar --main-class __APP_PKG__.Main -C build/classes .
    java -jar build/__APP_SLUG__.jar help
    java -jar build/__APP_SLUG__.jar add buy milk
    java -jar build/__APP_SLUG__.jar list

Data file: `%APPDATA%\__APP_SLUG__\tasks.txt`, or the folder in the `APP_DATA_DIR` environment variable.

## How to extend

1. New command: add a `case` in `Main.run`, put its logic in a method on `Store`, and keep printing in `Main`.
2. New behaviour: add a `public static void testSomething()` in `StoreTest` that uses `check(...)`.
   Run the tests; the last line must read `N passed, 0 failed`.
3. New stored field: change `Task` (record), `Task.toLine` and `Task.parse` together, then add a test
   that writes and reads the field back through `Store`.
