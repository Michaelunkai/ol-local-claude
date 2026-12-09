using __APP_CLASS__.Core;

namespace __APP_CLASS__;

/// <summary>
/// Command dispatcher. Exit codes: 0 ok, 1 runtime error (e.g. unknown id), 2 usage error.
/// Data file: env var APPFORGE_DATA_FILE if set, else %APPDATA%/__APP_SLUG__/items.json.
/// </summary>
public static class Program
{
    public const string DataFileEnvVar = "APPFORGE_DATA_FILE";

    public static int Main(string[] args)
    {
        try
        {
            return Run(args, DataPath(), Console.Out, Console.Error);
        }
        catch (Exception ex)
        {
            // Never print a stack trace to the user; one plain line is enough.
            Console.Error.WriteLine("error: " + ex.Message);
            return 1;
        }
    }

    public static string DataPath()
    {
        var overridePath = Environment.GetEnvironmentVariable(DataFileEnvVar);
        if (!string.IsNullOrWhiteSpace(overridePath))
        {
            return overridePath;
        }

        var appData = Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData);
        return Path.Combine(appData, "__APP_SLUG__", "items.json");
    }

    /// <summary>Runs one command. All I/O goes through the parameters so tests can call it.</summary>
    public static int Run(string[] args, string dataPath, TextWriter output, TextWriter error)
    {
        var command = args.Length > 0 ? args[0].ToLowerInvariant() : "help";
        var rest = args.Skip(1).ToArray();

        switch (command)
        {
            case "help":
            case "-h":
            case "--help":
                PrintUsage(output);
                return 0;

            case "add":
                return Add(rest, dataPath, output, error);

            case "list":
                return List(dataPath, output);

            case "done":
                return Done(rest, dataPath, output, error);

            default:
                error.WriteLine($"error: unknown command '{command}'");
                PrintUsage(error);
                return 2;
        }
    }

    private static int Add(string[] words, string dataPath, TextWriter output, TextWriter error)
    {
        var store = Store.Load(dataPath);
        try
        {
            var item = store.Add(string.Join(" ", words));
            store.Save(dataPath);
            output.WriteLine($"Added #{item.Id}: {item.Text}");
            return 0;
        }
        catch (ArgumentException)
        {
            error.WriteLine("error: add needs some text, e.g. add buy milk");
            return 2;
        }
    }

    private static int List(string dataPath, TextWriter output)
    {
        var store = Store.Load(dataPath);
        if (store.Items.Count == 0)
        {
            output.WriteLine("No items yet. Add one with: add <text>");
            return 0;
        }

        foreach (var item in store.Items)
        {
            output.WriteLine($"[{(item.Done ? "x" : " ")}] {item.Id}  {item.Text}");
        }

        return 0;
    }

    private static int Done(string[] words, string dataPath, TextWriter output, TextWriter error)
    {
        if (words.Length == 0 || !int.TryParse(words[0], out var id))
        {
            error.WriteLine("error: done needs an id number, e.g. done 1");
            return 2;
        }

        var store = Store.Load(dataPath);
        if (!store.MarkDone(id))
        {
            error.WriteLine($"error: no item with id {id}");
            return 1;
        }

        store.Save(dataPath);
        output.WriteLine($"Marked #{id} done");
        return 0;
    }

    private static void PrintUsage(TextWriter writer)
    {
        writer.WriteLine("__APP_NAME__ - a simple to-do list for the command line");
        writer.WriteLine("Usage: __APP_SLUG__ <command> [arguments]");
        writer.WriteLine("Commands:");
        writer.WriteLine("  add <text>    add an item, e.g. add buy milk");
        writer.WriteLine("  list          show all items ([x] = done)");
        writer.WriteLine("  done <id>     mark an item done, e.g. done 1");
        writer.WriteLine("  help          show this text");
    }
}
