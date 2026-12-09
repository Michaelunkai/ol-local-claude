# ttk Treeview table with click-to-sort columns

## When to use
A table of rows (files, orders, contacts) that the user sorts by clicking a column header. Numbers sort numerically, text case-insensitively.

## Files to change
- `__APP_IDENT__/ui.py` - add the `SortableTable` class; place it inside the main window frame.

## Code
```python
import tkinter as tk
from tkinter import ttk

COLUMNS = ("name", "size", "modified")
ROWS = [
    ("alpha.txt", 1200, "2026-01-03"),
    ("beta.log", 99000, "2026-02-11"),
    ("gamma.md", 450, "2025-12-30"),
]


def _sort_key(text):
    try:
        return (0, float(text), "")
    except ValueError:
        return (1, 0.0, str(text).lower())


class SortableTable(ttk.Frame):
    def __init__(self, parent, rows=()):
        super().__init__(parent)
        self.tree = ttk.Treeview(self, columns=COLUMNS, show="headings", selectmode="extended")
        for col in COLUMNS:
            self.tree.heading(col, text=col.title(), command=lambda c=col: self.sort_by(c, False))
            self.tree.column(col, width=160, anchor="w")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.set_rows(rows)

    def set_rows(self, rows):
        self.tree.delete(*self.tree.get_children())
        for row in rows:
            self.tree.insert("", "end", values=row)

    def sort_by(self, col, reverse):
        items = [(self.tree.set(k, col), k) for k in self.tree.get_children("")]
        items.sort(key=lambda pair: _sort_key(pair[0]), reverse=reverse)
        for pos, (_, k) in enumerate(items):
            self.tree.move(k, "", pos)
        self.tree.heading(col, command=lambda: self.sort_by(col, not reverse))


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Sortable table")
    SortableTable(root, ROWS).pack(fill="both", expand=True, padx=8, pady=8)
    root.mainloop()
```

## Test idea
Build `SortableTable(root, ROWS)`, call `sort_by("size", False)`, then read `tree.get_children()` and check the first row's `size` value is `450`. Call `sort_by("name", True)` and check descending order.

## DEMANDS line example
`ui: "Name"` (header present) and `run: "python -c ..."` => `"alpha.txt"` after sorting.

## Pitfalls
- `Treeview.set()` returns strings. Convert to float before comparing or `"99000"` sorts before `"450"`.
- `show="headings"` hides the empty tree column; without it an unwanted first column appears.
- Re-bind the heading command after each sort so the direction toggles.
