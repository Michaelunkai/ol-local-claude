"""Core logic for __APP_NAME__: tasks stored in a JSON file.

No printing and no argparse in this module. Every rule lives here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

DATA_ENV = "__APP_IDENT__".upper() + "_HOME"   # env var that overrides the data folder
FILE_NAME = "tasks.json"


def data_dir(override: str | None = None) -> Path:
    """Folder holding tasks.json: --data-dir flag, then the env var, then ~/.__APP_SLUG__."""
    if override:
        return Path(override).expanduser()
    env = os.environ.get(DATA_ENV)
    if env:
        return Path(env).expanduser()
    return Path.home() / ".__APP_SLUG__"


def store_path(override: str | None = None) -> Path:
    return data_dir(override) / FILE_NAME


def load_tasks(path: Path) -> list[dict]:
    """Return every task. A missing file means no tasks yet. Broken JSON raises ValueError."""
    path = Path(path)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"{path} is not valid JSON (line {e.lineno}); fix or delete it") from e
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON list")
    return data


def save_tasks(path: Path, tasks: list[dict]) -> None:
    """Write atomically: temp file first, then replace, so a crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def add_task(path: Path, text: str) -> dict:
    text = (text or "").strip()
    if not text:
        raise ValueError("task text is empty")
    tasks = load_tasks(path)
    next_id = max((t["id"] for t in tasks), default=0) + 1
    task = {"id": next_id, "text": text, "done": False}
    tasks.append(task)
    save_tasks(path, tasks)
    return task


def list_tasks(path: Path, include_done: bool = False) -> list[dict]:
    return [t for t in load_tasks(path) if include_done or not t["done"]]


def complete_task(path: Path, task_id: int) -> dict:
    tasks = load_tasks(path)
    for t in tasks:
        if t["id"] == task_id:
            t["done"] = True
            save_tasks(path, tasks)
            return t
    raise KeyError(f"no task with id {task_id}")


def format_task(task: dict) -> str:
    mark = "x" if task["done"] else " "
    return f"[{mark}] {task['id']}: {task['text']}"
