# Tkinter Enter-to-submit and Escape-to-cancel

## When to use
A small input form (add a task, login name, search box) where pressing Enter submits, Escape clears or closes, and focus goes to the next field on Tab.

## Files to change
- `__APP_IDENT__/ui.py` - bind these handlers on the entry widgets and the window.

## Code
```python
import tkinter as tk
from tkinter import ttk


class QuickAdd(ttk.Frame):
    def __init__(self, master, on_submit):
        super().__init__(master, padding=12)
        self.on_submit = on_submit
        self.var = tk.StringVar()
        self.entry = ttk.Entry(self, textvariable=self.var, width=36)
        self.entry.pack(side="left", fill="x", expand=True)
        self.button = ttk.Button(self, text="Add", command=self.submit)
        self.button.pack(side="left", padx=(8, 0))
        self.error = ttk.Label(self, text="", foreground="#c00")
        self.error.pack(side="bottom", anchor="w")

        self.entry.bind("<Return>", self._on_return)
        self.entry.bind("<KP_Enter>", self._on_return)
        self.entry.bind("<Escape>", lambda _e: self.clear())
        self.entry.focus_set()

    def _on_return(self, _event):
        self.submit()
        return "break"  # stop the default Entry binding from inserting a newline

    def submit(self):
        text = self.var.get().strip()
        if not text:
            self.error.config(text="Type something first.")
            self.entry.focus_set()
            return
        self.error.config(text="")
        self.on_submit(text)
        self.clear()

    def clear(self):
        self.var.set("")
        self.entry.focus_set()


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Enter to submit")
    QuickAdd(root, on_submit=lambda t: print("added:", t)).pack(fill="x")
    root.mainloop()
```

## Test idea
Create `QuickAdd(root, collected.append)`, set `var` to `"  milk "`, call `entry.event_generate("<Return>")` after `root.update()`, and assert `collected == ["milk"]` and `var.get() == ""`. Empty input must set the error label text.

## DEMANDS line example
`run: "python -c ...submit..."` => `"added: milk"` and `ui: "Add"` visible.

## Pitfalls
- Return `"break"` from the Return handler, or Tk runs its own handler too and you can get a double submit in some widgets.
- Bind `<KP_Enter>` as well; the numpad Enter sends a different keysym.
- Use `root.bind("<Return>")` only for default-button behaviour on dialogs; in a form with multiple entries, bind per entry.
