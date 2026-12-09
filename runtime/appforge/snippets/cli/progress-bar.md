# Single-line progress bar for CLI loops

## When to use
A long loop (copying files, processing rows) that should show `[#####-----] 50% 5/10` on one line and finish with a newline.

## Files to change
- `__APP_IDENT__/progress.py` (new) - paste the code below.

## Code
```python
import sys
import time


def progress_bar(done: int, total: int, width: int = 30, stream=sys.stderr) -> str:
    total = max(total, 1)
    frac = min(max(done / total, 0.0), 1.0)
    filled = int(round(frac * width))
    bar = "#" * filled + "-" * (width - filled)
    line = f"\r[{bar}] {frac * 100:5.1f}% {done}/{total}"
    if stream is not None and stream.isatty():
        stream.write(line)
        stream.flush()
    return line


def run_with_progress(items, work, stream=sys.stderr):
    total = len(items)
    results = []
    for i, item in enumerate(items, start=1):
        results.append(work(item))
        progress_bar(i, total, stream=stream)
    if stream is not None and stream.isatty():
        stream.write("\n")
    return results


if __name__ == "__main__":
    run_with_progress(range(20), lambda _: time.sleep(0.05))
```

## Test idea
`progress_bar(5, 10, width=10, stream=None)` must return a string containing `#####-----` and `50.0%`. A test with `io.StringIO()` (which is not a TTY) must not write anything to the stream.

## DEMANDS line example
`out: "10/10"` on the output of `python progress.py` when run on a terminal, or the final line `100.0%` in a captured run.

## Pitfalls
- Write progress to stderr so stdout stays pipeable.
- Only redraw on a TTY; on redirected output `\r` lines pile up in log files.
- `\r` does not clear a longer previous line; pad or keep a fixed width.
