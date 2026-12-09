# Tkinter menu bar with keyboard shortcuts

## When to use
Any desktop tkinter app that needs File/Edit/Help menus with accelerators (Ctrl+N, Ctrl+O, Ctrl+S, Ctrl+Q) that work from anywhere in the window.

## Files to change
- `__APP_IDENT__/ui.py` - add `build_menu(root, handlers)` and call it once in the window constructor.

## Code
```python
import tkinter as tk


def build_menu(root, handlers):
    """handlers: dict with keys new, open, save, quit, about."""
    menubar = tk.Menu(root)

    file_menu = tk.Menu(menubar, tearoff=False)
    file_menu.add_command(label="New", accelerator="Ctrl+N", command=handlers["new"])
    file_menu.add_command(label="Open...", accelerator="Ctrl+O", command=handlers["open"])
    file_menu.add_command(label="Save", accelerator="Ctrl+S", command=handlers["save"])
    file_menu.add_separator()
    file_menu.add_command(label="Exit", accelerator="Ctrl+Q", command=handlers["quit"])
    menubar.add_cascade(label="File", menu=file_menu)

    help_menu = tk.Menu(menubar, tearoff=False)
    help_menu.add_command(label="About", command=handlers["about"])
    menubar.add_cascade(label="Help", menu=help_menu)

    root.config(menu=menubar)

    # bind_all so shortcuts work even when a child widget has focus.
    root.bind_all("<Control-n>", lambda e: handlers["new"]())
    root.bind_all("<Control-o>", lambda e: handlers["open"]())
    root.bind_all("<Control-s>", lambda e: handlers["save"]())
    root.bind_all("<Control-q>", lambda e: handlers["quit"]())
    return menubar


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Menu demo")
    log = tk.Text(root, height=10, width=50)
    log.pack(fill="both", expand=True)

    def say(msg):
        return lambda: log.insert("end", msg + "\n")

    build_menu(root, {
        "new": say("new"), "open": say("open"), "save": say("save"),
        "quit": root.destroy, "about": say("about"),
    })
    root.mainloop()
```

## Test idea
Build the menu on a hidden root (`root.withdraw()`), call `root.event_generate("<Control-s>")` after focusing, and check a counter in the handler. Also check `root.nametowidget(root.cget("menu")).index("end")` is not `None`.

## DEMANDS line example
`ui: "File"` and `ui: "Exit"` (menu labels visible in the running window).

## Pitfalls
- `bind_all` on Ctrl+O while a Text widget is focused: Tk's default Text binding may still insert text. Return `"break"` from the handler when you consume the key.
- Accelerator text is display only. You must bind the key yourself.
- Use lambdas that take `*args` only if you bind with `<Control-n>` directly; the menu command passes no argument.
