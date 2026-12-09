package __APP_PKG__;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/** Task list logic backed by one text file (one task per line). No printing here. */
public final class Store {
    private final Path file;
    private final List<Task> tasks = new ArrayList<>();
    private int nextId = 1;

    private Store(Path file) {
        this.file = file;
    }

    /** Loads the file when it exists. A missing file means an empty list. */
    public static Store open(Path file) throws IOException {
        Store store = new Store(file);
        if (Files.exists(file)) {
            for (String line : Files.readAllLines(file, StandardCharsets.UTF_8)) {
                if (line.isBlank()) {
                    continue;
                }
                Task task = Task.parse(line);
                store.tasks.add(task);
                store.nextId = Math.max(store.nextId, task.id() + 1);
            }
        }
        return store;
    }

    public List<Task> all() {
        return List.copyOf(tasks);
    }

    /** Adds a task and saves the file. Throws IllegalArgumentException for a blank title. */
    public Task add(String title) throws IOException {
        String clean = Task.cleanTitle(title);
        if (clean.isEmpty()) {
            throw new IllegalArgumentException("title must not be empty");
        }
        Task task = new Task(nextId++, false, clean);
        tasks.add(task);
        save();
        return task;
    }

    /** Marks a task done and saves. Returns false when no task has that id. */
    public boolean markDone(int id) throws IOException {
        for (int i = 0; i < tasks.size(); i++) {
            Task task = tasks.get(i);
            if (task.id() == id) {
                if (!task.done()) {
                    tasks.set(i, new Task(id, true, task.title()));
                    save();
                }
                return true;
            }
        }
        return false;
    }

    private void save() throws IOException {
        Files.createDirectories(file.toAbsolutePath().getParent());
        List<String> lines = new ArrayList<>();
        for (Task task : tasks) {
            lines.add(task.toLine());
        }
        Files.write(file, lines, StandardCharsets.UTF_8);
    }
}
