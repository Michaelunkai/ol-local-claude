# Tkinter background worker thread that keeps the UI responsive

## When to use
A long job (download, scan, export) must not freeze the window. A worker thread does the work and pushes progress onto a queue; the UI thread polls the queue with `after()`.

## Files to change
- `__APP_IDENT__/worker.py` (new) - paste the code below.
- `__APP_IDENT__/ui.py` - create `Worker`, call `start()`, and poll with `after()`.

## Code
```python
import queue
import threading
import time
import tkinter as tk


def long_job(q, steps=5):
    try:
        for i in range(1, steps + 1):
            time.sleep(0.5)  # stand-in for real work
            q.put(("progress", i / steps))
        q.put(("done", "finished"))
    except Exception as exc:  # report failure to the UI instead of dying silently
        q.put(("error", str(exc)))


class Worker:
    def __init__(self, root, bar, status):
        self.root = root
        self.bar = bar
        self.status = status
        self.q = queue.Queue()
        self._thread = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self.status.config(text="Working...")
        self._thread = threading.Thread(target=long_job, args=(self.q,), daemon=True)
        self._thread.start()
        self.root.after(100, self._poll)

    def _poll(self):
        try:
            while True:
                kind, value = self.q.get_nowait()
                if kind == "progress":
                    self.bar["value"] = value * 100
                elif kind == "done":
                    self.status.config(text=str(value))
                    return
                elif kind == "error":
                    self.status.config(text=f"Error: {value}")
                    return
        except queue.Empty:
            pass
        self.root.after(100, self._poll)


if __name__ == "__main__":
    import tkinter.ttk as ttk

    root = tk.Tk()
    root.title("Background task")
    bar = ttk.Progressbar(root, length=300, maximum=100)
    bar.pack(padx=12, pady=8)
    status = ttk.Label(root, text="Idle")
    status.pack()
    worker = Worker(root, bar, status)
    ttk.Button(root, text="Start", command=worker.start).pack(pady=8)
    root.mainloop()
```

## Test idea
Call `long_job(q, steps=2)` directly with a `queue.Queue` (no Tk) and assert the queue holds two `progress` messages then `done`. Then start `Worker` on a hidden root and pump `root.update()` until the status text is `finished`.

## DEMANDS line example
`ui: "Start"` and `ui: "finished"` after the worker completes.

## Pitfalls
- Never touch widgets from the worker thread; tkinter is not thread-safe. Only the queue crosses threads.
- Keep the poll loop running only while the job is active; the code above stops at done/error.
- Make the thread `daemon=True` so the app can exit; call a cancel flag for clean shutdown if the job writes files.
