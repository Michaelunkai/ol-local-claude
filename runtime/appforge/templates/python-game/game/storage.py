"""High score file in %APPDATA%/<slug>/highscore.json. No pygame here."""
import json
import os
from pathlib import Path

from game import config as C


def data_dir():
    override = os.environ.get("APPFORGE_DATA_DIR")
    if override:
        d = Path(override)
    else:
        d = Path(os.environ.get("APPDATA") or str(Path.home())) / C.APP_SLUG
    d.mkdir(parents=True, exist_ok=True)
    return d


def high_score_path():
    return data_dir() / "highscore.json"


def load_high(path=None):
    """Best score saved so far. Missing or corrupt file -> 0."""
    try:
        data = json.loads(Path(path or high_score_path()).read_text(encoding="utf-8"))
        return max(0, int(data["best"]))
    except (OSError, ValueError, KeyError, TypeError):
        return 0


def save_high(score, path=None):
    """Keep the best of the saved and new score. Returns the stored best."""
    p = Path(path or high_score_path())
    best = max(load_high(p), int(score))
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"best": best}), encoding="utf-8")
    except OSError:
        pass  # a read-only AppData must not crash the game
    return best
