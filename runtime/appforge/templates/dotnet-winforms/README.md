# __APP_NAME__

Windows desktop app (C# / .NET 10 / Windows Forms). Add items, see the count, delete the selected item.
Items are saved to `%APPDATA%\__APP_SLUG__\items.json`.

## Layout

- `src/__APP_CLASS__/Program.cs` - entry point, starts `MainForm`.
- `src/__APP_CLASS__/MainForm.cs` - the window, built in code (no designer file).
- `src/__APP_CLASS__/Core/ItemStore.cs` - pure logic and JSON save/load. No UI code.
- `tests/__APP_CLASS__.Tests/` - xunit tests for `ItemStore`.

## Build, test, run

```
dotnet build src/__APP_CLASS__/__APP_CLASS__.csproj -c Release
dotnet test tests/__APP_CLASS__.Tests/__APP_CLASS__.Tests.csproj -c Release
dotnet run --project src/__APP_CLASS__/__APP_CLASS__.csproj
```

## How to extend

1. Put the logic first: add a method to `Core/ItemStore.cs` (or a new class in `Core/`).
2. Add a test for it in `tests/__APP_CLASS__.Tests/` and run `dotnet test`.
3. Add the control in `MainForm.BuildUi()`: set `Name`, `Text` and `AccessibleName`,
   then `Controls.Add` it to a panel in `_layout`. Use `FlowLayoutPanel` for rows of buttons,
   `TableLayoutPanel` for the page grid.
4. Wire events with `Click += (_, _) => ...`, call the Core method, then refresh the UI.
5. Every visible string is a user-facing demand: keep the text on the control so it can be checked.
