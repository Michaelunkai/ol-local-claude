# Colored terminal output that works on Windows

## When to use
Highlight errors, warnings and success in a CLI. Windows consoles ignore ANSI codes until virtual-terminal mode is enabled, and colors must be turned off when output is piped.

## Files to change
- `__APP_IDENT__/console.py` (new) - paste the code below; import `ok`, `warn`, `err` in the CLI.

## Code
```python
import ctypes
import os
import sys

RESET, RED, GREEN, YELLOW = "\033[0m", "\033[31m", "\033[32m", "\033[33m"
_enabled: bool | None = None


def _enable_windows_vt() -> bool:
    """Turn on ANSI escape handling in the Windows console. Returns True if colors are safe."""
    if os.name != "nt":
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        return bool(kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING))
    except (AttributeError, OSError):
        return False


def colors_on() -> bool:
    global _enabled
    if _enabled is None:
        forced_off = os.environ.get("NO_COLOR") is not None
        is_tty = sys.stdout.isatty()
        _enabled = (not forced_off) and is_tty and _enable_windows_vt()
    return _enabled


def paint(text: str, code: str) -> str:
    return f"{code}{text}{RESET}" if colors_on() else text


def ok(msg: str) -> str:
    return paint(msg, GREEN)


def warn(msg: str) -> str:
    return paint(msg, YELLOW)


def err(msg: str) -> str:
    return paint(msg, RED)


if __name__ == "__main__":
    print(ok("success"), warn("careful"), err("failed"))
```

## Test idea
`NO_COLOR=1 python console.py` must print plain text. `python console.py | more` (piped) must print plain text. Run it directly in a Windows Terminal window to see colored words.

## DEMANDS line example
`run: "python console.py"` => `"success careful failed"` (plain text when piped, which the checker does).

## Pitfalls
- `os.system("")` is a common hack that also enables VT mode, but it hides the result; the explicit `SetConsoleMode` call above is clearer.
- Always honour `NO_COLOR` and skip colors for non-TTY output so logs stay clean.
- Keep error text on stderr so colors do not corrupt piped stdout.
