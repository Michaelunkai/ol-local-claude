package __APP_PKG__;

import java.io.IOException;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Comparator;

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
        return Files.createTempDirectory("store-test").resolve("tasks.txt");
    }

    static void testAddAssignsIncreasingIds() throws IOException {
        Store store = Store.open(newFile());
        check(store.add("milk").id() == 1, "first task should get id 1");
        check(store.add("bread").id() == 2, "second task should get id 2");
        check(store.all().size() == 2, "store should hold 2 tasks");
    }

    static void testDonePersistsAcrossReopen() throws IOException {
        Path file = newFile();
        Store store = Store.open(file);
        store.add("milk");
        check(store.markDone(1), "markDone(1) should find the task");
        check(!store.markDone(9), "markDone(9) should report a missing id");
        Store reopened = Store.open(file);
        check(reopened.all().size() == 1, "reopened store should keep 1 task");
        check(reopened.all().get(0).done(), "task should still be done after reopen");
        check(reopened.add("eggs").id() == 2, "ids should continue after reopen");
    }

    static void testBlankTitleIsRejected() throws IOException {
        Store store = Store.open(newFile());
        try {
            store.add("   ");
        } catch (IllegalArgumentException expected) {
            check(store.all().isEmpty(), "rejected task must not be stored");
            return;
        }
        throw new AssertionError("blank title was accepted");
    }

    static void testTabsAndNewlinesAreFlattened() throws IOException {
        Path file = newFile();
        Store.open(file).add("a\tb\nc");
        Task task = Store.open(file).all().get(0);
        check(task.title().equals("a b c"), "title was stored as: " + task.title());
    }
}
