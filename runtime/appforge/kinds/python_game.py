"""kind python-game: 2D pygame game. Unit tests, headless smoke with screenshots, Start Menu install."""
from __future__ import annotations

import json
import re
import sys
import traceback
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,
                    count_tests_in_output, tail)

KIND = "python-game"
DESCRIPTION = "2D game in pygame (catch/dodge loop); headless smoke with screenshots; Start Menu install"
LANGUAGES = ["python"]
GUIDE = """python-game playbook (pygame, Windows):
LAYOUT: main.py = entry (play loop + APPFORGE_SMOKE branch). game/config.py = constants.
  game/state.py = PURE rules (no pygame): Game.step(dt, left, right), hud_lines(). game/render.py =
  pygame drawing only, reads state. game/storage.py = high score JSON in %APPDATA%.
LOOP: fixed timestep. Logic advances in FIXED_DT steps from an accumulator; render once per frame.
  Never move things by frame count; move by speed * dt (pixels per second).
SPRITES: use pygame.Rect and pygame.draw (rect/circle). Images optional. Sound optional (dummy driver).
TESTS: all rules in game/state.py, tested with unittest in tests/ (>=5, no window, no pygame import).
SMOKE IS REQUIRED: main.py must branch on APPFORGE_SMOKE=1: run APPFORGE_FRAMES frames with scripted
  input (Game.autopilot), save title.png and gameplay.png into APPFORGE_SHOT_DIR, print 'text:' lines
  for every HUD string and 'frames=.. score=.. state=..'. Exit 0.
DEMANDS: each demand must be visible text (ui: "SCORE") or stdout (out: "score="). Print the score line.
NEVER: no blocking input() / sleep loops, no 'Hello World', no TODO/Lorem, no window popups in smoke.
PITFALLS: pygame.Rect wants ints (wrap with int()); font needs pygame.init() first; state after game over
  must be reachable with SPACE; save high score only once per game over.
FINISH: appforge verify <dir> until PASS, then appforge install <dir>."""

ENTRY = "main.py"
MIN_TESTS = 5
SMOKE_FRAMES = 900
SMOKE_TIMEOUT = 180
MIN_NONDOM = 0.03     # a screenshot needs >=3% pixels that differ from its dominant colour
MIN_DIFF = 0.01       # title and gameplay must differ on >=1% of pixels (proves motion/state change)

_SKIP = {".appforge", "__pycache__", "build", "dist", ".git", ".venv", "venv"}
_PYGAME_RX = re.compile(r"^\s*(import\s+pygame|from\s+pygame)", re.M)
_SMELL_RX = re.compile(r"Hello World|\bTODO\b|Lorem", re.IGNORECASE)


def _py_files(d: Path):
    for f in Path(d).rglob("*"):
        if f.suffix.lower() in (".py", ".pyw") and f.is_file():
            rel = f.relative_to(d).parts
            if not any(p in _SKIP for p in rel[:-1]):
                yield f


def _meta(d: Path) -> dict:
    try:
        return json.loads((Path(d) / ".appforge.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _app_name(d: Path) -> str:
    return _meta(d).get("name") or Path(d).name


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def detect(d: Path) -> int:
    for f in _py_files(Path(d)):
        if _PYGAME_RX.search(f.read_text(encoding="utf-8", errors="replace")):
            return 80
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        written = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
        return Result(True, f"scaffolded {len(written)} files (python-game)",
                      artifacts=[str(Path(d) / ENTRY)])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(traceback.format_exc()))


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    entry = d / ENTRY
    if not entry.exists():
        return Result(False, f"{ENTRY} missing - run appforge new python-game")
    rc, out = run([sys.executable, "-m", "compileall", "-q", "."], cwd=d)
    if rc != 0:
        return Result(False, "compileall failed (syntax error)", tail(out))
    return Result(True, "compiled game sources", tail(out), artifacts=[str(entry)])


def test(d: Path, opts: dict) -> Result:
    rc, out = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=Path(d))
    n = count_tests_in_output(out)
    if rc != 0:
        return Result(False, f"unit tests failed (rc {rc})", tail(out), details={"tests": n})
    if n < MIN_TESTS:
        return Result(False, f"only {n} tests ran; need >= {MIN_TESTS} in tests/ (pure logic tests)",
                      tail(out), details={"tests": n})
    return Result(True, f"{n} unit tests passed (no window)", tail(out), details={"tests": n})


def _load(path: Path):
    from PIL import Image  # noqa: WPS433
    im = Image.open(path).convert("RGB")
    im.thumbnail((300, 300))
    return im


def _nondom(im) -> float:
    colors = im.getcolors(maxcolors=1_000_000) or []
    total = sum(c for c, _ in colors) or 1
    dom = max((c for c, _ in colors), default=total)
    return 1 - dom / total


def _changed_frac(a, b) -> float:
    from PIL import ImageChops  # noqa: WPS433
    diff = list(ImageChops.difference(a, b).convert("L").getdata())
    if not diff:
        return 0.0
    return sum(1 for v in diff if v > 24) / len(diff)


def _check(game_dir: Path, shot_dir: Path) -> Result:
    """Run the game headless in smoke mode and judge what it produced."""
    shot_dir.mkdir(parents=True, exist_ok=True)
    entry = game_dir / ENTRY
    if not entry.exists():
        return Result(False, f"{ENTRY} missing in {game_dir}")
    env = tool_env({"APPFORGE_SMOKE": "1", "APPFORGE_SHOT_DIR": str(shot_dir),
                    "APPFORGE_FRAMES": str(SMOKE_FRAMES), "SDL_VIDEODRIVER": "dummy",
                    "SDL_AUDIODRIVER": "dummy", "PYTHONUTF8": "1"})
    rc, out = run([sys.executable, ENTRY], cwd=game_dir, timeout=SMOKE_TIMEOUT, env=env)
    texts = [ln[len("text:"):].strip() for ln in out.splitlines() if ln.startswith("text:")]
    title_png, play_png = shot_dir / "title.png", shot_dir / "gameplay.png"
    det = {"stdout": out, "texts": texts, "screenshot": str(play_png),
           "title_screenshot": str(title_png), "exit_code": rc}
    if rc != 0:
        return Result(False, f"game crashed in smoke run (exit {rc}) - see traceback",
                      tail(out, 4000), details=det)
    if "frames=" not in out:
        return Result(False, "smoke run did not finish: no 'frames=' summary line", tail(out, 3000),
                      details=det)
    if not (title_png.exists() and play_png.exists()):
        return Result(False, "smoke run did not save title.png and gameplay.png (check APPFORGE_SHOT_DIR)",
                      tail(out, 3000), details=det)
    if len(texts) < 2:
        return Result(False, f"game shows only {len(texts)} HUD text(s); needs >= 2 (print them via hud_lines)",
                      tail(out, 3000), details=det)
    try:
        a, b = _load(title_png), _load(play_png)
    except ImportError as e:
        return Result(False, f"Pillow missing for screenshot checks: {e}. Run: python -m pip install --user "
                             "--break-system-packages pillow", details=det)
    na, nb = _nondom(a), _nondom(b)
    det["nondom"] = {"title": round(na, 4), "gameplay": round(nb, 4)}
    if na < MIN_NONDOM or nb < MIN_NONDOM:
        return Result(False, f"BLANK screenshot (title {na:.1%}, gameplay {nb:.1%}; need >= {MIN_NONDOM:.0%}). "
                             "Draw the game in render.py every frame.", tail(out, 3000), details=det)
    changed = _changed_frac(a, b)
    det["changed"] = round(changed, 4)
    if changed < MIN_DIFF:
        return Result(False, f"title and gameplay look the same ({changed:.1%} changed); the game never leaves "
                             "the title screen or does not draw play", tail(out, 3000), details=det)
    return Result(True, f"smoke ok: {rc=} {len(texts)} HUD texts, screenshots non-blank ({na:.0%}/{nb:.0%}), "
                        f"changed {changed:.0%}", tail(out, 3000), details=det)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    return _check(Path(d), evidence_dir(d) / "smoke")


def smells(d: Path) -> Result:
    bad, has_pg, has_smoke, has_loop = [], False, False, False
    for f in _py_files(Path(d)):
        txt = f.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(txt.splitlines(), 1):
            if _SMELL_RX.search(line):
                bad.append(f"{f.name}:{i}: {line.strip()[:80]}")
        has_pg |= bool(_PYGAME_RX.search(txt))
        has_smoke |= "APPFORGE_SMOKE" in txt
        has_loop |= "event.get" in txt and "while" in txt
    if bad:
        return Result(False, "placeholder text found - replace it with real content", "\n".join(bad[:20]))
    if not has_pg:
        return Result(False, "no pygame code found", "import pygame in main.py / game/render.py")
    if not has_smoke:
        return Result(False, "no headless smoke mode", "main.py must branch on APPFORGE_SMOKE=1 (see GUIDE)")
    if not has_loop:
        return Result(False, "no game loop", "use `while running:` with pygame.event.get() in main.py")
    return Result(True, "game loop, smoke mode and pygame code present; no placeholders")


def install(d: Path, opts: dict, build_res: Result) -> Result:
    try:
        import win_install  # noqa: WPS433
    except Exception:  # noqa: BLE001
        return Result(False, "win_install module missing")
    d = Path(d)
    r = win_install.install_app(_app_name(d), d, ENTRY, KIND)
    inst = (getattr(r, "details", None) or {}).get("install_dir")
    if r.ok and inst:
        opts["install_dir"] = inst
        (evidence_dir(d) / "install-dir.json").write_text(json.dumps({"install_dir": inst}), encoding="utf-8")
    return r


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    inst = opts.get("install_dir")
    p = evidence_dir(d) / "install-dir.json"
    if not inst and p.exists():
        inst = (_read_json(p) or {}).get("install_dir")
    if not inst:
        return Result(False, "no install_dir recorded - install step did not report one")
    game_dir = Path(inst)
    if not (game_dir / ENTRY).exists():
        return Result(False, f"installed {ENTRY} missing: {game_dir / ENTRY}")
    return _check(game_dir, evidence_dir(d) / "installed")


def rollback(d: Path, opts: dict) -> Result:
    try:
        import win_install  # noqa: WPS433
    except Exception:  # noqa: BLE001
        return Result(False, "win_install module missing")
    return win_install.rollback_app(_app_name(Path(d)))
