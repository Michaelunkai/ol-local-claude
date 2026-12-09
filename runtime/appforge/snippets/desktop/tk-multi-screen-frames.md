# Tkinter multi-screen app with stacked frames

## When to use
A tkinter app with several screens (home, detail, settings) where switching screens must be instant and keep each screen's state.

## Files to change
- `__APP_IDENT__/ui.py` - replace the single window class with the code below.
- `app.pyw` - unchanged (calls `run_app()`); make `run_app()` build `ScreenApp()` and call `mainloop()`.

## Code
```python
import tkinter as tk
from tkinter import ttk


class ScreenApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Multi-screen app")
        self.geometry("420x280")
        self._container = ttk.Frame(self)
        self._container.pack(fill="both", expand=True)
        self._container.grid_rowconfigure(0, weight=1)
        self._container.grid_columnconfigure(0, weight=1)
        self._screens = {}
        for cls in (HomeScreen, DetailScreen):
            frame = cls(self._container, self)
            self._screens[cls.__name__] = frame
            frame.grid(row=0, column=0, sticky="nsew")
        self.show("HomeScreen")

    def show(self, name, **kwargs):
        frame = self._screens[name]
        if hasattr(frame, "on_show"):
            frame.on_show(**kwargs)
        frame.tkraise()


class HomeScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=16)
        ttk.Label(self, text="Home", font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Button(self, text="Open detail",
                   command=lambda: app.show("DetailScreen", title="Item 1")).pack(anchor="w", pady=12)


class DetailScreen(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, padding=16)
        self.title_var = tk.StringVar()
        ttk.Label(self, textvariable=self.title_var, font=("Segoe UI", 14)).pack(anchor="w")
        ttk.Button(self, text="Back", command=lambda: app.show("HomeScreen")).pack(anchor="w", pady=12)

    def on_show(self, title="", **_):
        self.title_var.set(title)


if __name__ == "__main__":
    ScreenApp().mainloop()
```

## Test idea
Create `ScreenApp()`, call `app.withdraw()`, then `app.show("DetailScreen", title="X")` and assert `app._screens["DetailScreen"].title_var.get() == "X"`. Then `app.destroy()`. Run under `pytest` with a real display (Windows desktop).

## DEMANDS line example
`ui: "Open detail"` and `ui: "Back"` (both must appear on screen; pair with a smoke run).

## Pitfalls
- Every screen must be gridded into the same cell with `sticky="nsew"`, or screens collapse to zero size.
- Pass data via `show(name, **kwargs)`, not by reaching into other frames.
- Create frames once; re-creating them on every navigation loses state and leaks widgets.
