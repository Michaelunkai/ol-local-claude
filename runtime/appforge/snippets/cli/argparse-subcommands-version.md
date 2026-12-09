# argparse CLI with subcommands and --version

## When to use
A Python CLI with `tool add ...`, `tool list`, `tool done ID`, plus `--version` and `--help`.

## Files to change
- `__APP_IDENT__/cli.py` - replace the parser builder with `build_parser()` below; keep `main()` returning an int.
- `__APP_IDENT__/__init__.py` - `__version__ = "0.1.0"`.

## Code
```python
from __future__ import annotations

import argparse
import sys

__version__ = "0.1.0"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tasks", description="Keep a list of tasks.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    add = sub.add_parser("add", help="add a task")
    add.add_argument("text", nargs="+", help="task text")
    add.set_defaults(func=cmd_add)

    lst = sub.add_parser("list", help="list tasks")
    lst.add_argument("--done", action="store_true", help="show only finished tasks")
    lst.set_defaults(func=cmd_list)

    done = sub.add_parser("done", help="mark a task finished")
    done.add_argument("id", type=int, help="task number from 'list'")
    done.set_defaults(func=cmd_done)
    return parser


TASKS: list[dict] = []


def cmd_add(args) -> int:
    TASKS.append({"id": len(TASKS) + 1, "text": " ".join(args.text), "done": False})
    print(f"added #{TASKS[-1]['id']}")
    return 0


def cmd_list(args) -> int:
    for t in TASKS:
        if args.done and not t["done"]:
            continue
        mark = "x" if t["done"] else " "
        print(f"[{mark}] {t['id']}. {t['text']}")
    return 0


def cmd_done(args) -> int:
    for t in TASKS:
        if t["id"] == args.id:
            t["done"] = True
            print(f"done #{args.id}")
            return 0
    print(f"no task #{args.id}", file=sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
```

## Test idea
`main(["--version"])` raises `SystemExit(0)` and prints the version. `main(["add","buy","milk"])` returns 0; `main(["done","9"])` returns 1. Use `capsys` in pytest.

## DEMANDS line example
`run: "python -m tasks --version"` => `"tasks 0.1.0"` and `run: "python -m tasks add buy milk"` => `"added #1"`.

## Pitfalls
- `required=True` on subparsers stops a bare command from silently doing nothing (Python 3.7+).
- Keep `main(argv)` taking a list so tests need no subprocess.
- Module-level `TASKS` persists only within one process; the real app loads from a file (see config recipe).
