package __APP_PKG__;

import java.io.IOException;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;

/**
 * Self-contained test runner (no JUnit). Every static method whose name starts with "test"
 * is one test. Prints "N passed, M failed" and exits 1 when any test fails.
 */
public final class StoreTest {
    private StoreTest() {
    }

    public static void main(String[] args) {
        Method[] methods = StoreTest.class.getDeclaredMethods();
        Arrays.sort(methods, Comparator.comparing(Method::getName));
        int passed = 0;
        int failed = 0;
        for (Method method : methods) {
            if (!method.getName().startsWith("test") || !Modifier.isStatic(method.getModifiers())) {
                continue;
            }
            try {
                method.invoke(null);
                passed++;
            } catch (IllegalAccessException | InvocationTargetException e) {
                failed++;
                System.out.println("FAILED " + method.getName() + ": " + e.getCause());
            }
        }
        System.out.println(passed + " passed, " + failed + " failed");
        if (failed > 0) {
            System.exit(1);
        }
    }

    static void check(boolean condition, String message) {
        if (!condition) {
            throw new AssertionError(message);
        }
    }

    static Path newFile() throws IOException {
        return Files.createTempDirectory("store-test").resolve("tasks.json");
    }

    static void testAddTrimsAndCollapsesSpaces() throws IOException {
        Store store = Store.open(newFile());
        store.add("   buy   milk  ");
        check(store.all().equals(List.of("buy milk")), "stored as: " + store.all());
        check(store.count() == 1, "count should be 1");
    }

    static void testBlankTaskIsRejected() throws IOException {
        Store store = Store.open(newFile());
        try {
            store.add("   ");
        } catch (IllegalArgumentException expected) {
            check(store.count() == 0, "rejected task must not be stored");
            return;
        }
        throw new AssertionError("blank task was accepted");
    }

    static void testDeleteRemovesByPosition() throws IOException {
        Store store = Store.open(newFile());
        store.add("first");
        store.add("second");
        store.delete(0);
        check(store.all().equals(List.of("second")), "left: " + store.all());
        try {
            store.delete(5);
        } catch (IllegalArgumentException expected) {
            return;
        }
        throw new AssertionError("delete(5) should fail for a 1-item list");
    }

    static void testSavedTasksReloadWithSpecialCharacters() throws IOException {
        Path file = newFile();
        Store.open(file).add("say \"hi\" \\ ok");
        List<String> reloaded = Store.open(file).all();
        check(reloaded.equals(List.of("say \"hi\" \\ ok")), "reloaded as: " + reloaded);
    }

    static void testMissingFileMeansEmptyList() throws IOException {
        Store store = Store.open(Files.createTempDirectory("store-test").resolve("none.json"));
        check(store.all().isEmpty(), "a missing file should give an empty list");
    }
}
