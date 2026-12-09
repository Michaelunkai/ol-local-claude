using __APP_CLASS__.Core;
using Xunit;

namespace __APP_CLASS__.Tests;

public class ProgramTests
{
    private static string TempFile()
    {
        var dir = Path.Combine(Path.GetTempPath(), "__APP_SLUG__-tests", Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        return Path.Combine(dir, "items.json");
    }

    private static (int Code, string Out, string Err) Invoke(string dataPath, params string[] args)
    {
        var output = new StringWriter();
        var error = new StringWriter();
        var code = Program.Run(args, dataPath, output, error);
        return (code, output.ToString(), error.ToString());
    }

    [Fact]
    public void Add_then_list_shows_the_item()
    {
        var path = TempFile();

        var added = Invoke(path, "add", "buy", "milk");
        var listed = Invoke(path, "list");

        Assert.Equal(0, added.Code);
        Assert.Contains("Added #1: buy milk", added.Out);
        Assert.Equal(0, listed.Code);
        Assert.Contains("[ ] 1  buy milk", listed.Out);
    }

    [Fact]
    public void Done_marks_item_and_persists()
    {
        var path = TempFile();
        Invoke(path, "add", "send invoice");

        var done = Invoke(path, "done", "1");
        var listed = Invoke(path, "list");

        Assert.Equal(0, done.Code);
        Assert.Contains("[x] 1  send invoice", listed.Out);
    }

    [Fact]
    public void Unknown_id_and_unknown_command_return_error_codes()
    {
        var path = TempFile();

        var missing = Invoke(path, "done", "42");
        var unknown = Invoke(path, "explode");

        Assert.Equal(1, missing.Code);
        Assert.Contains("no item with id 42", missing.Err);
        Assert.Equal(2, unknown.Code);
        Assert.Contains("unknown command 'explode'", unknown.Err);
    }

    [Fact]
    public void Help_lists_commands()
    {
        var result = Invoke(TempFile(), "help");

        Assert.Equal(0, result.Code);
        Assert.Contains("Commands:", result.Out);
        Assert.Contains("add <text>", result.Out);
    }
}
