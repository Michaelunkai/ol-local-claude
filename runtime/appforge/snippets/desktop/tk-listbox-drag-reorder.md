# Tkinter listbox with drag and drop reordering

## When to use
A to-do or playlist list where the user reorders items by dragging them with the mouse.

## Files to change
- `__APP_IDENT__/ui.py` - add `DragList` and bind it into the window.

## Code
```python
import tkinter as tk


class DragList(tk.Listbox):
    def __init__(self, master, items=(), **kw):
        super().__init__(master, selectmode="single", activestyle="none", **kw)
        for item in items:
            self.insert("end", item)
        self._drag_index = None
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_motion)
        self.bind("<ButtonRelease-1>", self._on_release)

    def items(self):
        return list(self.get(0, "end"))

    def _on_press(self, event):
        self._drag_index = self.nearest(event.y)
        self.selection_clear(0, "end")
        self.selection_set(self._drag_index)

    def _on_motion(self, event):
        if self._drag_index is None:
            return
        target = self.nearest(event.y)
        if target == self._drag_index:
            return
        text = self.get(self._drag_index)
        self.delete(self._drag_index)
        self.insert(target, text)
        self._drag_index = target
        self.selection_clear(0, "end")
        self.selection_set(target)

    def _on_release(self, _event):
        self._drag_index = None


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Reorder")
    lb = DragList(root, ["write", "test", "ship"], height=8)
    lb.pack(padx=12, pady=12)
    root.mainloop()
```

## Test idea
Build `DragList(root, ["a", "b", "c"])`. Simulate: `lb._drag_index = 0`, then call `lb._on_motion` with a fake event whose `y` maps to index 2 (use `lb.bbox(2)[1] + 1` as `y` after `lb.update()`). Assert `lb.items() == ["b", "c", "a"]`.

## DEMANDS line example
`run: "python -c \"...items()...\""` => `"['b', 'c', 'a']"` after the scripted drag.

## Pitfalls
- `nearest()` returns the index under the cursor even outside the items; clamp when the list is empty.
- Delete+insert keeps the item text but not per-item data. For objects, keep a parallel list of ids and reorder that too.
- Call `update()` before using `bbox`; it is empty until the widget is drawn.
