# Exit codes and stderr error reporting for CLIs

## When to use
Scripts and CI call your tool, so success, usage error, and runtime failure must return distinct exit codes, and errors must go to stderr while data goes to stdout.

## Files to change
- `__APP_IDENT__/errors.py` (new) - paste the code below.
- `__APP_IDENT__/cli.py` - wrap `main()` with `run_cli()`.

## Code
```python
from __future__ import annotations

import sys
from typing import Callable

EXIT_OK = 0
EXIT_FAILURE = 1      # the command ran but failed (not found, I/O error)
EXIT_USAGE = 2        # bad arguments (argparse also uses 2)
EXIT_INTERRUPT = 130  # Ctrl+C, 128 + SIGINT


class AppError(Exception):
    """Expected failure with a message for the user; exits with EXIT_FAILURE."""


def run_cli(main: Callable[[list[str] | None], int], argv: list[str] | None = None) -> int:
    try:
        return main(argv)
    except SystemExit as exc:  # argparse calls sys.exit on bad args and --help
        code = exc.code
        return code if isinstance(code, int) else (EXIT_FAILURE if code else EXIT_OK)
    except AppError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_FAILURE
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return EXIT_INTERRUPT
    except Exception as exc:  # unexpected: one line for the user, traceback only with DEBUG
        print(f"unexpected error: {exc}", file=sys.stderr)
        return EXIT_FAILURE


if __name__ == "__main__":
    def boom(_argv):
        raise AppError("no task #9")
    sys.exit(run_cli(boom))
```

## Test idea
`run_cli(lambda a: (_ for _ in ()).throw(AppError("x")))` returns `1` and writes `error: x` to stderr (capsys). `run_cli(lambda a: 0)` returns `0`. Check `python errors.py; echo $?` gives `1`.

## DEMANDS line example
`run: "python errors.py"` => exit code `1` and `out: "error: no task #9"` on stderr.

## Pitfalls
- `sys.exit("message")` prints to stderr but exits with 1 and skips your cleanup; prefer the explicit codes above.
- Do not print tracebacks to end users; keep them behind a `--debug` flag.
- Document the exit codes in `--help` so scripts can rely on them.
