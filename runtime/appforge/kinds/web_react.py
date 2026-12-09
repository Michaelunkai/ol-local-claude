"""web-react kind: React 19 + TypeScript + Vite. Professional web stack, built to dist/index.html (file:// ok).

build: npm install + tsc --noEmit + vite build. test: vitest run (fails on 0 tests).
smoke / post_install: headless Edge over CDP (reuses web_app's page check). install: Edge app-mode via win_install.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from common import (Result, run, substitute_tree, names, TEMPLATES, evidence_dir, tail,  # noqa: E402
                    count_tests_in_output)

try:
    import web_app as _wa  # reuse the headless Edge DevTools page check
except Exception:  # noqa: BLE001
    _wa = None

KIND = "web-react"
DESCRIPTION = "React 19 + TypeScript + Vite web app (tested with vitest, built to dist/index.html)"
LANGUAGES = ["typescript"]
GUIDE = """WEB-REACT PLAYBOOK (React 19 + TypeScript + Vite)
Start: appforge new web-react "<Name>" --dir <folder>. You get a working app: task list with add,
check off, remove, filter (All/Open/Done), open-count, and an About view (state routing).
Layout:
  src/logic.ts         pure functions and types (no React). Unit tested in src/logic.test.ts.
  src/App.tsx          UI: state (useState), event handlers, rendering. Keep rules out of here.
  src/App.test.tsx     component tests: render(<App />), fireEvent, assert visible text with screen.
  src/main.tsx         mounts <App/> into #root. Do not change.
  src/styles.css       styling (light and dark).
  index.html           page title (__APP_NAME__ is replaced at scaffold time).
Add a feature: 1) pure function in logic.ts  2) test in logic.test.ts  3) wire it in App.tsx with
setTasks((prev) => fn(prev, ...))  4) visible label or heading + a test in App.test.tsx.
Add a view: extend the View type, add a nav button, add a branch in the view switch.
Rules: no CDN, no remote scripts or fonts, no router library needed (simple state routing is fine),
vite.config.ts must keep base './' (dist must open from file://). Every list needs an empty state.
Never leave placeholder text (Hello World, TODO, Lorem) or an empty screen.
Check: appforge verify <dir>  (npm install, tsc type check, vite build, vitest, headless Edge render
+ screenshot, DEMANDS.md checks). Fix every FAIL line, run verify again.
Then: appforge install <dir>  (copies dist/ to %LOCALAPPDATA%\\Programs\\AppForge, Start Menu +
Desktop shortcuts, re-checks the installed copy, rolls back on failure).
Commands (run by hand): npm test  |  npm run build  |  npm run dev
"""

BANNED = ["hello world", "todo", "lorem ipsum"]
_NPM = ["cmd", "/c", "npm"]   # npm is a .cmd shim on Windows: subprocess needs cmd /c
_NPX = ["cmd", "/c", "npx"]


def _app_name(d: Path) -> str:
    try:
        return str(json.loads((Path(d) / ".appforge.json").read_text(encoding="utf-8")).get("name") or Path(d).name)
    except Exception:  # noqa: BLE001
        return Path(d).name


def _dist_index(d: Path) -> Path:
    return Path(d) / "dist" / "index.html"


def detect(d: Path) -> int:
    d = Path(d)
    pj = d / "package.json"
    if not pj.is_file():
        return 0
    try:
        data = json.loads(pj.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return 0
    deps = {**(data.get("dependencies") or {}), **(data.get("devDependencies") or {})}
    return 80 if ("react" in deps and "vite" in deps) else 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    written = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
    return Result(True, f"scaffolded {len(written)} files from templates/{KIND}",
                  artifacts=[str(p) for p in written])


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    if not (d / "package.json").is_file():
        return Result(False, "package.json missing: scaffold with appforge new web-react")
    rc, out = run(_NPM + ["install", "--no-audit", "--no-fund"], cwd=d, timeout=900)
    if rc != 0:
        return Result(False, f"npm install failed (rc {rc})", tail(out, 4000))
    rc, out = run(_NPM + ["run", "build"], cwd=d, timeout=600)
    idx = _dist_index(d)
    if rc != 0 or not idx.is_file():
        return Result(False, f"build failed (rc {rc}): see the first error line below",
                      tail(out, 5000), artifacts=[])
    html = idx.read_text(encoding="utf-8", errors="replace")
    remote = re.findall(r"""(?:src|href)\s*=\s*["'](https?:)?//[^"']+""", html, re.I)
    if remote:
        return Result(False, "dist/index.html loads remote assets: remove CDN links (offline app)",
                      tail(out, 2000), artifacts=[str(idx)])
    return Result(True, f"built dist/index.html ({len(list((d / 'dist').rglob('*.js')))} js file(s))",
                  tail(out, 1500), artifacts=[str(idx)], details={"dist": str(d / "dist")})


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    src = d / "src"
    if not (src.is_dir() and list(src.glob("*.test.ts*"))):
        return Result(False, "no test files: add src/logic.test.ts with vitest tests", details={"tests": 0})
    rc, out = run(_NPX + ["vitest", "run"], cwd=d, timeout=600)
    plain = re.sub(r"\x1b\[[0-9;]*m", "", out)   # vitest colours its summary
    m = re.search(r"Tests\s+(?:(\d+) failed\s*\|\s*)?(\d+) passed", plain)
    n = int(m.group(2)) if m else count_tests_in_output(plain)
    failed = int(m.group(1) or 0) if m else 0
    ok = rc == 0 and failed == 0 and n > 0
    summary = f"{n} tests passed" if ok else f"{n} tests counted, {failed} failed (rc {rc})"
    if n == 0:
        summary += " - 0 tests ran (add tests that call the logic functions)"
    return Result(ok, summary, tail(out, 4000), details={"tests": n})


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    idx = _dist_index(d)
    if not idx.is_file():
        return Result(False, "no dist/index.html to run: build first")
    if _wa is None:
        return Result(False, "web_app module unavailable: cannot drive headless Edge")
    return _wa._page_check(idx, evidence_dir(d), "verify")


def smells(d: Path) -> Result:
    d = Path(d)
    problems = []
    for name in ("index.html", "src/App.tsx", "src/logic.ts", "src/main.tsx"):
        if not (d / name).is_file():
            problems.append(f"missing {name}")
    for f in [d / "index.html", *sorted((d / "src").glob("*.ts*"))] if (d / "src").is_dir() else []:
        low = f.read_text(encoding="utf-8", errors="replace").lower()
        for b in BANNED:
            if b in low:
                problems.append(f"{f.relative_to(d).as_posix()} contains '{b}': placeholder text is not allowed")
    app = d / "src" / "App.tsx"
    if app.is_file() and not re.search(r"<h1[^>]*>\s*[{\w][^<]*</h1>", app.read_text(encoding="utf-8", errors="replace")):
        problems.append("src/App.tsx has no <h1> title")
    vc = d / "vite.config.ts"
    if vc.is_file() and "base: './'" not in vc.read_text(encoding="utf-8", errors="replace").replace('"', "'"):
        problems.append("vite.config.ts must set base: './' so dist opens from file://")
    return Result(not problems, "; ".join(problems) if problems else "no empty/placeholder smells",
                  "\n".join(problems))


def _wi():
    try:
        import win_install
        return win_install
    except Exception:  # noqa: BLE001
        return None


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    wi = _wi()
    if wi is None:
        return Result(False, "win_install module unavailable: cannot install")
    dist = d / "dist"
    if not _dist_index(d).is_file():
        return Result(False, "dist/index.html missing: build first")
    return wi.install_app(_app_name(d), dist, "index.html", KIND)


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    wi = _wi()
    if wi is None or _wa is None:
        return Result(False, "win_install or web_app module unavailable")
    name = _app_name(d)
    m = wi._read_manifest(wi._slug(name))
    if not m:
        return Result(False, f"installed manifest not found for '{name}'")
    idx = Path(m["install_dir"]) / "index.html"
    if not idx.is_file():
        return Result(False, f"installed index.html not found at {idx}")
    r = _wa._page_check(idx, evidence_dir(d), "installed")
    r.details["installed_path"] = str(idx)
    r.summary = "installed copy: " + r.summary
    return r


def rollback(d: Path, opts: dict) -> Result:
    wi = _wi()
    if wi is None:
        return Result(False, "win_install module unavailable: cannot roll back")
    return wi.rollback_app(_app_name(Path(d)))
