# Dark theme for ttk widgets

## When to use
A tkinter app that must look dark (Frames, Labels, Buttons, Entries, Treeview) without a third-party theme package.

## Files to change
- `__APP_IDENT__/theme.py` (new) - paste the code below.
- `__APP_IDENT__/ui.py` - call `apply_dark(root)` right after creating `tk.Tk()`.

## Code
```python
import tkinter as tk
from tkinter import ttk

PALETTE = {
    "bg": "#1e1e1e",
    "panel": "#252526",
    "fg": "#e6e6e6",
    "muted": "#9da5b4",
    "accent": "#3b82f6",
    "field": "#2d2d30",
    "select": "#094771",
}


def apply_dark(root):
    p = PALETTE
    root.configure(background=p["bg"])
    style = ttk.Style(root)
    style.theme_use("clam")  # 'clam' honours background colours; 'vista' does not
    style.configure(".", background=p["bg"], foreground=p["fg"], fieldbackground=p["field"])
    style.configure("TFrame", background=p["bg"])
    style.configure("TLabel", background=p["bg"], foreground=p["fg"])
    style.configure("Muted.TLabel", background=p["bg"], foreground=p["muted"])
    style.configure("TButton", background=p["panel"], foreground=p["fg"], padding=6, borderwidth=0)
    style.map("TButton", background=[("active", p["accent"]), ("pressed", p["accent"])])
    style.configure("TEntry", fieldbackground=p["field"], foreground=p["fg"], insertcolor=p["fg"])
    style.configure("Treeview", background=p["field"], fieldbackground=p["field"], foreground=p["fg"], rowheight=24)
    style.configure("Treeview.Heading", background=p["panel"], foreground=p["fg"])
    style.map("Treeview", background=[("selected", p["select"])])
    style.map("Treeview.Heading", background=[("active", p["accent"])])
    return style


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Dark demo")
    apply_dark(root)
    frame = ttk.Frame(root, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Dark mode").pack(anchor="w")
    ttk.Entry(frame).pack(fill="x", pady=8)
    ttk.Button(frame, text="OK").pack(anchor="e")
    root.mainloop()
```

## Test idea
`root = tk.Tk(); apply_dark(root); assert root.cget("background") == "#1e1e1e"`. Then `ttk.Style(root).lookup("TLabel", "background") == "#1e1e1e"`.

## DEMANDS line example
`ui: "Dark mode"` (label renders) plus manual screenshot check that background is dark.

## Pitfalls
- Classic `tk.Listbox`, `tk.Text` and `tk.Canvas` do not use ttk styles; set their `bg`/`fg` directly.
- Call `apply_dark` before creating widgets, or existing widgets keep the default colours until re-created.
- On Windows the default theme ignores button background; switching to `clam` is required.
