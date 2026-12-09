# Config file with defaults, TOML or JSON, and environment override

## When to use
A CLI that reads `config.toml` (or `.json`) from a per-user folder, falls back to built-in defaults for missing keys, and lets an environment variable point at another folder.

## Files to change
- `__APP_IDENT__/config.py` (new) - paste the code below. Uses `tomllib` (Python 3.11+ standard library).

## Code
```python
from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path

DEFAULTS = {
    "data_dir": str(Path.home() / "tasks-data"),
    "default_list": "inbox",
    "verbose": False,
}


def config_path() -> Path:
    base = os.environ.get("TASKS_CONFIG_DIR") or str(Path.home() / ".tasks")
    return Path(base) / "config.toml"


def load_config(path: Path | None = None) -> dict:
    path = path or config_path()
    cfg = dict(DEFAULTS)
    if not path.exists():
        return cfg
    if path.suffix == ".json":
        loaded = json.loads(path.read_text(encoding="utf-8"))
    else:
        with path.open("rb") as fh:
            loaded = tomllib.load(fh)
    for key, value in loaded.items():
        if key in DEFAULTS and type(value) is type(DEFAULTS[key]):
            cfg[key] = value
    return cfg


if __name__ == "__main__":
    print(load_config())
```

## Test idea
Write `verbose = true` to a temp `config.toml` and assert `load_config(p)["verbose"] is True`. Write `verbose = "yes"` and assert it falls back to `False` (wrong type is ignored). Unknown keys must not appear in the result.

## DEMANDS line example
`run: "python -m tasks --config-check"` => `"default_list"` in the output, and `file: "config.toml"` present after a save command.

## Pitfalls
- `tomllib` only reads TOML; to write TOML use a library or write JSON.
- Open TOML in binary mode (`"rb"`), required by `tomllib`.
- Type-check values against the defaults so `"true"` (a string) cannot silently become a truthy setting.
