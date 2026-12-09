"""__APP_NAME__ data rules: an ordered list of text items saved as JSON in AppData. No Qt in this file."""
from __future__ import annotations

import json
import os
from pathlib import Path

APP_SLUG = "__APP_SLUG__"


def default_data_file() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_SLUG / "items.json"


class ItemStore:
    """Holds the items shown in the list. Call load() once at start and save() after changes."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_data_file()
        self.items: list[str] = []

    def add(self, text: str) -> bool:
        clean = (text or "").strip()
        if not clean:
            return False
        self.items.append(clean)
        return True

    def delete(self, index: int) -> str:
        if index < 0 or index >= len(self.items):
            raise IndexError(f"no item at position {index}")
        return self.items.pop(index)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"items": self.items}, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            raw = data.get("items", []) if isinstance(data, dict) else []
            self.items = [str(x).strip() for x in raw if str(x).strip()]
        except (OSError, ValueError):
            self.items = []
