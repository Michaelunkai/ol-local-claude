# Settings JSON stored in %APPDATA% with safe atomic save

## When to use
Persist user preferences (theme, font size, last folder) between runs on Windows, with defaults for missing or corrupt files.

## Files to change
- `__APP_IDENT__/settings.py` (new) - paste the code below.
- Callers - `load_settings()` at startup, `save_settings()` on change.

## Code
```python
import json
import os
import tempfile
from pathlib import Path

DEFAULTS = {"theme": "dark", "font_size": 12, "autosave": True}


def settings_path(app_name="MyApp"):
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / app_name / "settings.json"


def load_settings(app_name="MyApp"):
    path = settings_path(app_name)
    try:
        with path.open("r", encoding="utf-8") as fh:
            loaded = json.load(fh)
    except (OSError, json.JSONDecodeError):
        loaded = {}
    if not isinstance(loaded, dict):
        loaded = {}
    # Keep only known keys so a stale or hand-edited file cannot inject junk.
    return {**DEFAULTS, **{k: v for k, v in loaded.items() if k in DEFAULTS}}


def save_settings(settings, app_name="MyApp"):
    path = settings_path(app_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = {k: settings.get(k, default) for k, default in DEFAULTS.items()}
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(clean, fh, indent=2)
    os.replace(tmp, path)  # atomic on Windows when both paths are on one volume
    return path
```

## Test idea
Set `APPDATA` to a temp dir with `monkeypatch.setenv`, call `save_settings({"theme": "light"})`, then `load_settings()` and assert `theme == "light"` and `font_size == 12`. Write `"not json"` into the file and assert defaults come back.

## DEMANDS line example
`file: "%APPDATA%/MyApp/settings.json"` (file exists after the user changes a setting).

## Pitfalls
- Write to a temp file and `os.replace`; a direct write that crashes halfway leaves corrupt JSON.
- Use `encoding="utf-8"` everywhere.
- Never store secrets here in plain text; use Windows Credential Manager instead.
