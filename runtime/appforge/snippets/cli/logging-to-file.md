# Logging to a rotating file plus console

## When to use
A CLI or background script that must keep a log file for support (`%LOCALAPPDATA%\tasks\tasks.log`) with rotation, while the console shows only warnings unless `--verbose` is set.

## Files to change
- `__APP_IDENT__/log.py` (new) - paste the code below.
- `__APP_IDENT__/cli.py` - call `setup_logging(verbose=args.verbose)` first thing in `main()`.

## Code
```python
from __future__ import annotations

import logging
import logging.handlers
import os
from pathlib import Path


def log_path(app: str = "tasks") -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "state")
    folder = Path(base) / app
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{app}.log"


def setup_logging(verbose: bool = False, app: str = "tasks") -> logging.Logger:
    logger = logging.getLogger(app)
    if logger.handlers:  # avoid duplicate handlers when main() runs twice in tests
        return logger
    logger.setLevel(logging.DEBUG)

    file_handler = logging.handlers.RotatingFileHandler(
        log_path(app), maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))

    console = logging.StreamHandler()  # stderr by default
    console.setLevel(logging.INFO if verbose else logging.WARNING)
    console.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))

    logger.addHandler(file_handler)
    logger.addHandler(console)
    return logger


if __name__ == "__main__":
    log = setup_logging(verbose=True)
    log.info("started")
    log.warning("something odd")
    print(log_path())
```

## Test idea
Call `setup_logging()` with `LOCALAPPDATA` set to a temp dir, log `"hello"` and check the file contains `hello`. Call `setup_logging()` twice and check `len(logger.handlers) == 2`.

## DEMANDS line example
`run: "python log.py"` then `file: "%LOCALAPPDATA%/tasks/tasks.log"` and `out: "started"` inside that file.

## Pitfalls
- Never log secrets or full file contents; log the action and the id.
- Use `logging.getLogger(app)`, not the root logger, so third-party libraries do not flood the file.
- Keep `RotatingFileHandler` limits set; an unbounded log fills the disk.
