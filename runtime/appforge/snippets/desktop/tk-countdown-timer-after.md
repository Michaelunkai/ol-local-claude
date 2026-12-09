# Tkinter countdown timer with after()

## When to use
A timer or pomodoro widget: start, pause/resume, reset, and a beep at zero. Uses `after()` so the UI never blocks.

## Files to change
- `__APP_IDENT__/ui.py` - add the `Countdown` frame and place it in the window.

## Code
```python
import tkinter as tk


class Countdown(tk.Frame):
    def __init__(self, master, seconds=60):
        super().__init__(master, padx=16, pady=16)
        self.total = seconds
        self.remaining = seconds
        self._job = None
        self.label = tk.Label(self, font=("Consolas", 32))
        self.label.pack()
        self.start_btn = tk.Button(self, text="Start", width=10, command=self.toggle)
        self.start_btn.pack(pady=8)
        tk.Button(self, text="Reset", width=10, command=self.reset).pack()
        self._render()

    @staticmethod
    def fmt(seconds):
        m, s = divmod(max(0, int(seconds)), 60)
        return f"{m:02d}:{s:02d}"

    def _render(self):
        self.label.config(text=self.fmt(self.remaining))

    def toggle(self):
        if self._job is not None:  # running -> pause
            self.after_cancel(self._job)
            self._job = None
            self.start_btn.config(text="Resume")
            return
        if self.remaining <= 0:
            self.remaining = self.total
        self.start_btn.config(text="Pause")
        self._tick()

    def _tick(self):
        self._render()
        if self.remaining <= 0:
            self._job = None
            self.start_btn.config(text="Start")
            self.bell()
            return
        self.remaining -= 1
        self._job = self.after(1000, self._tick)

    def reset(self):
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        self.remaining = self.total
        self.start_btn.config(text="Start")
        self._render()


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Countdown")
    Countdown(root, seconds=90).pack()
    root.mainloop()
```

## Test idea
Create `Countdown(root, seconds=2)`, call `toggle()`, then `root.update()` and `time.sleep(2.2)` with `root.update()` in a loop; assert `remaining == 0` and `_job is None`. Check `fmt(75) == "01:15"`.

## DEMANDS line example
`ui: "Start"` (button) and `run: "python -c \"import ..._fmt..\"" => "01:30"`.

## Pitfalls
- Never `time.sleep` in a tkinter callback; it freezes the window.
- Cancel the pending `after` id on pause/reset, or the timer keeps ticking twice as fast.
- Keep the total in one place (`self.total`) so reset restores the same value.
