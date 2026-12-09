# Tkinter canvas bar chart that redraws on resize

## When to use
Simple charts (sales per month, counts per category) inside a tkinter window without a plotting library.

## Files to change
- `__APP_IDENT__/ui.py` - add `BarChart`; feed it `(label, value)` pairs from your logic layer.

## Code
```python
import tkinter as tk


class BarChart(tk.Canvas):
    PAD = 40

    def __init__(self, master, data=(), **kw):
        kw.setdefault("background", "white")
        kw.setdefault("highlightthickness", 0)
        super().__init__(master, **kw)
        self.data = list(data)
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_data(self, data):
        self.data = list(data)
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 2 * self.PAD or h < 2 * self.PAD or not self.data:
            return
        max_v = max(v for _, v in self.data) or 1
        slot = (w - 2 * self.PAD) / len(self.data)
        bar_w = slot * 0.6
        base = h - self.PAD
        self.create_line(self.PAD, base, w - self.PAD, base, fill="#444")
        for i, (label, value) in enumerate(self.data):
            x0 = self.PAD + i * slot + (slot - bar_w) / 2
            x1 = x0 + bar_w
            y0 = base - (value / max_v) * (base - self.PAD)
            self.create_rectangle(x0, y0, x1, base, fill="#3b82f6", outline="")
            self.create_text((x0 + x1) / 2, y0 - 10, text=str(value), fill="#222")
            self.create_text((x0 + x1) / 2, base + 14, text=label, fill="#222")


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Chart")
    chart = BarChart(root, [("Jan", 12), ("Feb", 30), ("Mar", 18)], width=480, height=300)
    chart.pack(fill="both", expand=True)
    root.mainloop()
```

## Test idea
With a hidden root, call `chart.set_data([("a", 1), ("b", 2)])`, `chart.update()`, then count canvas items of type `rectangle` with `chart.find_withtag("all")` filtered by `chart.type(i) == "rectangle"`; expect 2.

## DEMANDS line example
`ui: "Jan"` (axis label visible) and `ui: "30"` (value label visible).

## Pitfalls
- Winfo sizes are 1 before the window is mapped; the `<Configure>` redraw handles that.
- Divide by `max_v or 1` so an all-zero dataset does not crash.
- Scale every bar in pixels from the same baseline, or heights look wrong.
