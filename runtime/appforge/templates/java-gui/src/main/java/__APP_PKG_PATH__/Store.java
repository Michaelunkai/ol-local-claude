package __APP_PKG__;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/** Task list logic. Pure Java, no Swing. Saved as a JSON array of strings. */
public final class Store {
    private final Path file;
    private final List<String> tasks = new ArrayList<>();

    private Store(Path file) {
        this.file = file;
    }

    /** Loads the file when it exists. A missing file means an empty list. */
    public static Store open(Path file) throws IOException {
        Store store = new Store(file);
        if (Files.exists(file)) {
            store.tasks.addAll(parse(Files.readString(file, StandardCharsets.UTF_8)));
        }
        return store;
    }

    public List<String> all() {
        return List.copyOf(tasks);
    }

    public int count() {
        return tasks.size();
    }

    /** Adds a task and saves. Throws IllegalArgumentException when the text is blank. */
    public void add(String text) throws IOException {
        String clean = text == null ? "" : text.trim().replaceAll("\\s+", " ");
        if (clean.isEmpty()) {
            throw new IllegalArgumentException("Type a task first.");
        }
        tasks.add(clean);
        save();
    }

    /** Removes the task at a zero-based position and saves. */
    public void delete(int index) throws IOException {
        if (index < 0 || index >= tasks.size()) {
            throw new IllegalArgumentException("No task at position " + index + ".");
        }
        tasks.remove(index);
        save();
    }

    private void save() throws IOException {
        Path parent = file.toAbsolutePath().getParent();
        Files.createDirectories(parent);
        Files.writeString(file, toJson(tasks), StandardCharsets.UTF_8);
    }

    static String toJson(List<String> items) {
        StringBuilder sb = new StringBuilder("[\n");
        for (int i = 0; i < items.size(); i++) {
            sb.append("  \"").append(escape(items.get(i))).append('"');
            sb.append(i + 1 < items.size() ? ",\n" : "\n");
        }
        return sb.append("]\n").toString();
    }

    static String escape(String s) {
        return s.replace("\\", "\\\\")
                .replace("\"", "\\\"")
                .replace("\n", "\\n")
                .replace("\r", "\\r")
                .replace("\t", "\\t");
    }

    /** Reads every quoted string in the array, undoing the escapes written by escape(). */
    static List<String> parse(String json) {
        List<String> out = new ArrayList<>();
        int i = 0;
        int n = json.length();
        while (i < n) {
            if (json.charAt(i) != '"') {
                i++;
                continue;
            }
            i++;
            StringBuilder sb = new StringBuilder();
            while (i < n && json.charAt(i) != '"') {
                char c = json.charAt(i);
                if (c == '\\' && i + 1 < n) {
                    char next = json.charAt(i + 1);
                    sb.append(next == 'n' ? '\n' : next == 'r' ? '\r' : next == 't' ? '\t' : next);
                    i += 2;
                } else {
                    sb.append(c);
                    i++;
                }
            }
            i++;
            out.add(sb.toString());
        }
        return out;
    }
}
