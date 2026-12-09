"""Pure logic for __APP_NAME__. No tkinter here, so it is unit-testable."""
import json
import os
from pathlib import Path

APP_SLUG = "__APP_SLUG__"


def default_store_path() -> Path:
    """%APPDATA%/__APP_SLUG__/items.json on Windows (home folder elsewhere)."""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP_SLUG / "items.json"


def clean_text(text: str) -> str:
    """Trim user input. Raises ValueError for empty input."""
    value = (text or "").strip()
    if not value:
        raise ValueError("Type something in the box first.")
    return value


class ItemStore:
    """The list of items the user sees. path=None keeps it in memory only."""

    def __init__(self, path=None):
        self.path = Path(path) if path else None
        self.items = self._load()

    def _load(self):
        if self.path is None or not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []  # corrupt file: start empty instead of crashing
        if not isinstance(data, list):
            return []
        return [str(x) for x in data if str(x).strip()]

    def save(self):
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.items, indent=2), encoding="utf-8")

    def add(self, text: str) -> str:
        value = clean_text(text)
        self.items.append(value)
        self.save()
        return value

    def delete(self, index: int) -> str:
        if not 0 <= index < len(self.items):
            raise IndexError("Select an item in the list first.")
        removed = self.items.pop(index)
        self.save()
        return removed

    def count(self) -> int:
        return len(self.items)
