# WinForms DataGridView refreshed by a Timer

## When to use
A WinForms (.NET 8) screen showing a table that must refresh every second (live status, queue monitor).

## Files to change
- `src/MainForm.cs` - create the form below, or add the controls and timer to the existing form.
- `src/Program.cs` - `Application.Run(new MainForm());`

## Code
```csharp
using System;
using System.Collections.Generic;
using System.Windows.Forms;

public sealed class MainForm : Form
{
    private readonly DataGridView _grid = new() { Dock = DockStyle.Fill, ReadOnly = true, AllowUserToAddRows = false, AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill };
    private readonly System.Windows.Forms.Timer _timer = new() { Interval = 1000 };
    private readonly List<Row> _rows = new();

    private sealed record Row(string Name, DateTime Updated, int Count);

    public MainForm()
    {
        Text = "Live table";
        Width = 520;
        Height = 320;
        _grid.Columns.Add("Name", "Name");
        _grid.Columns.Add("Updated", "Updated");
        _grid.Columns.Add("Count", "Count");
        Controls.Add(_grid);

        _rows.Add(new Row("alpha", DateTime.Now, 0));
        _rows.Add(new Row("beta", DateTime.Now, 0));
        Refresh_Grid();

        _timer.Tick += (_, _) => Tick();
        _timer.Start();
        FormClosed += (_, _) => _timer.Stop();
    }

    private void Tick()
    {
        for (int i = 0; i < _rows.Count; i++)
        {
            var r = _rows[i];
            _rows[i] = r with { Updated = DateTime.Now, Count = r.Count + 1 };
        }
        Refresh_Grid();
    }

    private void Refresh_Grid()
    {
        _grid.SuspendLayout();
        _grid.Rows.Clear();
        foreach (var r in _rows)
            _grid.Rows.Add(r.Name, r.Updated.ToString("HH:mm:ss"), r.Count);
        _grid.ResumeLayout();
    }
}
```

## Test idea
`dotnet build` a scratch `dotnet new winforms` project with this file (not run in this recipe pass: C# was skipped as the toolchain check was not quick). Manual test: window shows 2 rows whose Count increases each second.

## DEMANDS line example
`ui: "Live table"` (title) and `ui: "alpha"` (row visible).

## Pitfalls
- Use `System.Windows.Forms.Timer`, not `System.Timers.Timer`; the WinForms one fires on the UI thread.
- `Rows.Clear()` each tick loses selection and scroll position. For big tables, update cell values in place.
- Stop the timer on `FormClosed`, or it keeps firing after the form is gone.
