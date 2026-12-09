"""Command-line entry point: argparse subcommands that call core.py."""
from __future__ import annotations

import argparse
import sys

from . import __version__, core


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="__APP_SLUG__",
        description="__APP_NAME__: keep a list of tasks in a JSON file.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--data-dir", help="folder for tasks.json (default: env var or home folder)")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    add = sub.add_parser("add", help="add a task")
    add.add_argument("text", nargs="+", help="task text, e.g. add buy milk")

    ls = sub.add_parser("list", help="list open tasks")
    ls.add_argument("--all", action="store_true", help="include finished tasks")

    done = sub.add_parser("done", help="mark a task as finished")
    done.add_argument("id", type=int, help="task id shown by list")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    path = core.store_path(args.data_dir)
    try:
        if args.command == "add":
            task = core.add_task(path, " ".join(args.text))
            print(f"Added #{task['id']}: {task['text']}")
        elif args.command == "list":
            tasks = core.list_tasks(path, include_done=args.all)
            if not tasks:
                print("No tasks." if args.all else "No open tasks.")
            for t in tasks:
                print(core.format_task(t))
        elif args.command == "done":
            task = core.complete_task(path, args.id)
            print(f"Done #{task['id']}: {task['text']}")
    except (ValueError, KeyError) as e:
        print(f"error: {e.args[0] if e.args else e}", file=sys.stderr)
        return 1
    return 0
