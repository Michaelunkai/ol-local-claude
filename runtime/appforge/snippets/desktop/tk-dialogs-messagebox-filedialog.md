# Tkinter dialogs: messagebox and file open/save

## When to use
Confirm a destructive action, show an error, or let the user pick a file to open or save.

## Files to change
- `__APP_IDENT__/ui.py` - import `messagebox` and `filedialog`; call these helpers from menu or button handlers.

## Code
```python
import tkinter as tk
from tkinter import filedialog, messagebox

TEXT_TYPES = [("Text files", "*.txt"), ("Markdown", "*.md"), ("All files", "*.*")]


def confirm_delete(parent, name):
    return messagebox.askyesno(
        "Delete item",
        f"Delete '{name}'? This cannot be undone.",
        icon="warning",
        parent=parent,
    )


def show_error(parent, text):
    messagebox.showerror("Something went wrong", text, parent=parent)


def pick_open_file(parent):
    path = filedialog.askopenfilename(parent=parent, title="Open", filetypes=TEXT_TYPES)
    return path or None  # empty string on cancel


def pick_save_file(parent, default_name="untitled.txt"):
    path = filedialog.asksaveasfilename(
        parent=parent, title="Save as", initialfile=default_name,
        defaultextension=".txt", filetypes=TEXT_TYPES,
    )
    return path or None


def load_text(parent):
    path = pick_open_file(parent)
    if not path:
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return path, fh.read()
    except OSError as exc:
        show_error(parent, f"Could not open {path}:\n{exc}")
        return None


if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    print(confirm_delete(root, "demo"))
```

## Test idea
Monkeypatch `messagebox.askyesno` and `filedialog.askopenfilename` with stubs returning `True` and a temp file path; call `load_text(root)` and assert the returned text. Stub to `""` and assert `None`.

## DEMANDS line example
`ui: "Open..."` (menu) and `file: "<dir>/sample.txt"` after saving through the dialog.

## Pitfalls
- Always pass `parent=`, otherwise the dialog can open behind the main window.
- `askopenfilename` returns `""` on cancel, not `None`. Normalise it.
- Read files with `encoding="utf-8"` explicitly; the Windows default is cp1252 and breaks on Unicode.
