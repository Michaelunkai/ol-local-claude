# __APP_NAME__

Desktop app (tkinter, Windows). Start it with `pythonw app.pyw` or the Start Menu shortcut.

Files:
- `app.pyw` - entry point (no console window).
- `__APP_IDENT__/logic.py` - data rules and JSON save to `%APPDATA%/__APP_SLUG__/items.json`.
- `__APP_IDENT__/ui.py` - the window: header, input row, list, status label, Delete button.
- `tests/test_logic.py` - unit tests. Run: `python -m unittest discover -s tests -v`.

## How to extend

1. Logic first: add a method to `ItemStore` in `logic.py` and a test in `tests/test_logic.py`.
2. Screen: add a `ttk.Frame` subclass in `ui.py` (one frame per screen), lay out widgets with `grid`.
3. Every widget needs visible text: a `ttk.Button(text="Save")`, a `ttk.Label(text="...")`.
4. Put the new screen in `run_app()` (or switch frames from a button command).
5. Never call `time.sleep` or long loops on the UI thread; use `root.after(ms, fn)` instead.
6. Run the tests, then `python -m compileall -q .`, then `appforge verify`.
