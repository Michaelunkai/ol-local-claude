# __APP_NAME__

Desktop app (PySide6 / Qt 6, Windows). Start it with `pythonw app.pyw` or the Start Menu shortcut.

Files:
- `app.pyw` - entry point (no console window).
- `__APP_IDENT__/model.py` - item rules and JSON save to `%APPDATA%/__APP_SLUG__/items.json` (no Qt).
- `__APP_IDENT__/main_window.py` - `MainWindow`: menu bar (File, Help), toolbar, status bar, tabs
  (Items: input + Add + list + Delete; About). `run_app()` starts the event loop.
- `tests/test_model.py` - logic tests. `tests/test_main_window.py` - headless widget tests.
- Run tests: `set QT_QPA_PLATFORM=offscreen` then `python -m unittest discover -s tests -t . -v`.

## How to extend

1. Rules first: add a method to `ItemStore` in `model.py` and a test in `tests/test_model.py`.
2. New screen: add a `QWidget` subclass in `main_window.py` with a layout (`QVBoxLayout`/`QHBoxLayout`).
   Give every button and label real text. Add it with `self.tabs.addTab(page, "Title")`.
3. New menu item: `self.menuBar().addMenu("Name").addAction("Text")` and connect `triggered` to a method.
4. Never block the UI thread (no `time.sleep`, no long loops). Use `QTimer.singleShot` or worker threads.
5. Widget tests: `QT_QPA_PLATFORM=offscreen`, click buttons with `.click()`, assert `.text()` values.
6. Run the tests, then `appforge verify <dir>` until PASS, then `appforge install <dir>`.
