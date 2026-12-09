# __APP_NAME__

A command-line to-do list written in C# on .NET 8.

## Build, test, run

    dotnet test tests/__APP_CLASS__.Tests/__APP_CLASS__.Tests.csproj
    dotnet publish src/__APP_CLASS__/__APP_CLASS__.csproj -c Release -r win-x64 --self-contained false -o publish
    publish\__APP_SLUG__.exe help

## Commands

    __APP_SLUG__ add buy milk     add an item (exit 0; empty text exits 2)
    __APP_SLUG__ list             show items, [x] = done
    __APP_SLUG__ done 1           mark item 1 done (unknown id exits 1)
    __APP_SLUG__ help             usage

Exit codes: 0 ok, 1 runtime error, 2 usage error.

## Where data lives

Default: `%APPDATA%\__APP_SLUG__\items.json`.
Set env var `APPFORGE_DATA_FILE` to use another file (tests and smoke runs do this).

## Layout

- `src/__APP_CLASS__/Program.cs` - command dispatch and console I/O only
- `src/__APP_CLASS__/Core/Store.cs` - pure to-do logic plus JSON load/save
- `tests/__APP_CLASS__.Tests/` - xunit tests for Store and the commands

## How to extend

1. Logic first: add a method to `Core/Store.cs` (no Console calls in Core).
2. Test it: add a `[Fact]` in `tests/__APP_CLASS__.Tests/StoreTests.cs`, run `dotnet test`.
3. Wire a command: add a `case "name":` in `Program.Run` and a private method
   that returns an exit code. Print results with `output.WriteLine`, errors with `error.WriteLine`.
4. Test the command through `Program.Run` in `ProgramTests.cs` (use a temp data file).
5. Update the usage text in `PrintUsage` so `help` lists the new command.
