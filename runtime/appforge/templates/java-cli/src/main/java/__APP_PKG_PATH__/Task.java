package __APP_PKG__;

/** One task. Immutable: Store replaces the record when something changes. */
public record Task(int id, boolean done, String title) {

    public Task {
        if (id < 1) {
            throw new IllegalArgumentException("task id must be 1 or more, got " + id);
        }
        title = cleanTitle(title);
    }

    /** Collapses tabs and line breaks so one task always fits on one line of the file. */
    public static String cleanTitle(String raw) {
        return raw == null ? "" : raw.replaceAll("[\\t\\r\\n]+", " ").trim();
    }

    /** Parses one line written by toLine(): id, TAB, 1 or 0, TAB, title. */
    public static Task parse(String line) {
        String[] parts = line.split("\t", 3);
        if (parts.length != 3) {
            throw new IllegalArgumentException("corrupt task line: " + line);
        }
        return new Task(Integer.parseInt(parts[0].trim()), "1".equals(parts[1]), parts[2]);
    }

    public String toLine() {
        return id + "\t" + (done ? "1" : "0") + "\t" + title;
    }

    /** Text shown by the list command, e.g. "[ ] 2 buy milk". */
    public String render() {
        return (done ? "[x] " : "[ ] ") + id + " " + title;
    }
}
