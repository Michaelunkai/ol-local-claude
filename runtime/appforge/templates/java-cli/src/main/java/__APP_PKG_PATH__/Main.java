package __APP_PKG__;

import java.io.IOException;
import java.io.PrintStream;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Arrays;

/** Command-line entry point. Parses the command and calls Store. Keep business logic out of here. */
public final class Main {
    /** Environment variable that overrides the data folder (smoke tests use it). */
    static final String DATA_ENV = "APP_DATA_DIR";
    static final String FILE_NAME = "tasks.txt";

    private Main() {
    }

    public static void main(String[] args) {
        int code;
        try {
            code = run(args, System.out, System.err);
        } catch (IOException e) {
            System.err.println("Error: cannot read or write the task file: " + e.getMessage());
            code = 1;
        } catch (IllegalArgumentException e) {
            System.err.println("Error: " + e.getMessage());
            code = 1;
        }
        System.exit(code);
    }

    /** Runs one command and returns the process exit code. */
    static int run(String[] args, PrintStream out, PrintStream err) throws IOException {
        String cmd = args.length == 0 ? "help" : args[0];
        String[] rest = Arrays.copyOfRange(args, Math.min(1, args.length), args.length);
        switch (cmd) {
            case "help", "-h", "--help" -> {
                out.print(usage());
                return 0;
            }
            case "add" -> {
                return add(String.join(" ", rest), out, err);
            }
            case "list" -> {
                return list(out);
            }
            case "done" -> {
                return done(rest, out, err);
            }
            default -> {
                err.println("Unknown command: " + cmd);
                err.print(usage());
                return 2;
            }
        }
    }

    static int add(String title, PrintStream out, PrintStream err) throws IOException {
        if (title.isBlank()) {
            err.println("Usage: add <title>    example: add buy milk");
            return 2;
        }
        Task task = open().add(title);
        out.println("Added #" + task.id() + ": " + task.title());
        return 0;
    }

    static int list(PrintStream out) throws IOException {
        var tasks = open().all();
        if (tasks.isEmpty()) {
            out.println("No tasks yet. Add one with: add <title>");
            return 0;
        }
        for (Task task : tasks) {
            out.println(task.render());
        }
        return 0;
    }

    static int done(String[] rest, PrintStream out, PrintStream err) throws IOException {
        if (rest.length != 1) {
            err.println("Usage: done <id>");
            return 2;
        }
        int id;
        try {
            id = Integer.parseInt(rest[0]);
        } catch (NumberFormatException e) {
            err.println("Not a task id: " + rest[0]);
            return 2;
        }
        if (!open().markDone(id)) {
            err.println("No task with id " + id);
            return 1;
        }
        out.println("Marked done #" + id);
        return 0;
    }

    static Store open() throws IOException {
        return Store.open(dataDir().resolve(FILE_NAME));
    }

    /** APP_DATA_DIR if set, else %APPDATA%\__APP_SLUG__, else the user home folder. */
    static Path dataDir() {
        String override = System.getenv(DATA_ENV);
        if (override != null && !override.isBlank()) {
            return Paths.get(override);
        }
        String appData = System.getenv("APPDATA");
        Path base = (appData != null && !appData.isBlank())
                ? Paths.get(appData)
                : Paths.get(System.getProperty("user.home"));
        return base.resolve("__APP_SLUG__");
    }

    static String usage() {
        return """
                __APP_NAME__ - keep a list of tasks.

                Usage:
                  java -jar <jar> add <title>     add a task
                  java -jar <jar> list            show all tasks
                  java -jar <jar> done <id>       mark a task done
                  java -jar <jar> help            show this text

                Data file: %APPDATA%\\__APP_SLUG__\\tasks.txt (or APP_DATA_DIR\\tasks.txt).
                """;
    }
}
