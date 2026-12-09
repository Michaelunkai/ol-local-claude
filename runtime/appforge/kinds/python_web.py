"""python-web: FastAPI web app (uvicorn), Jinja2 HTML page, SQLite store, pytest tests.

Install = pip deps (--user) + copy to %LOCALAPPDATA%/Programs/AppForge/<slug> + Start Menu
launcher (launch.pyw opens the browser) + CLI shim `<slug>` that runs the server (PORT env).
"""
from __future__ import annotations

import html.parser
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import sysconfig
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,  # noqa: E402
                    count_tests_in_output, tail, SKIP_DIRS)

KIND = "python-web"
DESCRIPTION = "Python web app: FastAPI + uvicorn, Jinja2 HTML page, JSON API, SQLite, pytest"
LANGUAGES = ["python"]
GUIDE = """python-web playbook (FastAPI web app served by uvicorn, runs on localhost)
Layout: app/main.py = routes (FastAPI app object `app`); app/store.py = SQLite functions only;
templates/index.html = Jinja2 page; run.py = starts the server (env PORT, HOST, DATA_DB);
launch.pyw = Start-menu launcher; tests/ = pytest with the `client` fixture from conftest.py.
Add an API feature: 1) store.py function  2) pydantic model (ItemIn style, validators for blanks)
  3) @app.get/post/delete in main.py  4) pytest test for success AND one 422/404 case.
Add a page feature: change templates/index.html; the server renders data with {{ value }}.
Each user requirement = one DEMANDS.md line with VISIBLE text on the page, e.g.
  - [ ] Home page | ui: "My Items"
  - [ ] Adds an item | ui: "Added."   (text shown after a successful add, if you change the JS)
Rules: never print placeholders; blank input must be rejected (422); every route needs a test.
Tests: python -m pytest -q tests  (0 tests = FAIL). Tests must use the client fixture so DATA_DB is temp.
Pitfalls: do not import flask/django/tkinter in this kind. Do not hard-code ports (use PORT env).
Keep the package folder name `app`. Packages: edit requirements.txt, then appforge verify (it pip installs).
"""
PY = sys.executable
PLACEHOLDERS = ("Hello World", "TODO", "Lorem")
WEB_RE = re.compile(r"^\s*(?:from|import)\s+(?:fastapi|flask)\b", re.M)
CREATE_NO_WINDOW = 0x08000000


def _read(f: Path) -> str:
    try:
        return Path(f).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _files(d: Path, pattern: str):
    d = Path(d)
    for f in d.rglob(pattern):
        if not any(part in SKIP_DIRS for part in f.relative_to(d).parts[:-1]):
            yield f


def _meta(d: Path) -> dict:
    try:
        return json.loads(_read(Path(d) / ".appforge.json"))
    except ValueError:
        return {}


def _name_slug(d: Path) -> tuple[str, str]:
    """(display name, slug). Display name from .appforge.json, else folder name."""
    name = _meta(d).get("name") or Path(d).name
    return name, names(name)["__APP_SLUG__"]


def _in_venv() -> bool:
    return sys.prefix != sys.base_prefix


def _externally_managed() -> bool:
    return (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists() and not _in_venv()


def _pip_flags() -> list[str]:
    flags = []
    if not _in_venv():
        flags.append("--user")
    if _externally_managed():
        flags.append("--break-system-packages")  # PEP 668 (uv Python); limited to --user site
    return flags


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wi():
    try:
        import win_install  # shared helper, optional
        return win_install
    except Exception:  # noqa: BLE001
        return None


def detect(d: Path) -> int:
    d = Path(d)
    if not d.is_dir():
        return 0
    if any(WEB_RE.search(_read(f)) for f in _files(d, "*.py")):
        return 75
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        written = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(repr(e)))
    return Result(True, f"python-web project created ({len(written)} files)", artifacts=[])


def _pip_requirements(d: Path) -> tuple[int, str]:
    if not (Path(d) / "requirements.txt").exists():
        return 0, "no requirements.txt"
    return run([PY, "-m", "pip", "install", *_pip_flags(), "-r", "requirements.txt"], cwd=d, timeout=900)


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    if not (d / "app" / "main.py").exists():
        return Result(False, "app/main.py missing: the FastAPI app object `app` must live there")
    rc0, out0 = _pip_requirements(d)
    if rc0 != 0:
        return Result(False, "pip install -r requirements.txt failed (see log)", tail(out0))
    rc, out = run([PY, "-m", "compileall", "-q", "."], cwd=d, timeout=300)
    if rc != 0:
        return Result(False, "compileall failed: a .py file has a syntax error (see log)", tail(out0 + out))
    rc2, out2 = run([PY, "-c", "import app.main"], cwd=d, timeout=120)
    if rc2 != 0:
        return Result(False, "import app.main failed: fix the import or the error in app/ (see log)",
                      tail(out0 + out + out2))
    return Result(True, "requirements installed, compiled, app.main imports",
                  tail(out0 + out + out2), artifacts=[d / "app"])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    has_tests = (d / "tests").is_dir() and any((d / "tests").glob("test_*.py"))
    if not has_tests:
        return Result(False, "0 tests ran: write tests/test_*.py (at least one per demand), then verify again",
                      details={"tests": 0})
    rc0, _ = run([PY, "-c", "import pytest, httpx"], cwd=d, timeout=60)
    if rc0 != 0:
        return Result(False, "pytest or httpx missing: build installs requirements.txt; run verify again")
    rc, out = run([PY, "-m", "pytest", "-q", "tests"], cwd=d, timeout=300)
    n = count_tests_in_output(out)
    if rc in (4, 5) or n == 0:
        return Result(False, "0 tests ran - tests/ must contain test functions", tail(out), details={"tests": 0})
    if rc != 0:
        return Result(False, f"tests failed (pytest exit {rc}): read the FAILED/ERROR lines",
                      tail(out), details={"tests": n})
    return Result(True, f"{n} tests passed (pytest)", tail(out), details={"tests": n})


# ---- live probe: start server, hit it like a user would, stop it -------------------------------
class _Texts(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.out: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.out.append(" ".join(data.split()))


def _visible_texts(page: str) -> list[str]:
    p = _Texts()
    p.feed(page)
    return p.out


def _http(method: str, url: str, body=None) -> tuple[int, str]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def _kill(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], timeout=30)  # our process tree only
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def _probe(cmd: list, cwd: Path, label: str, wait: int = 40) -> Result:
    port = _free_port()
    tmp = Path(tempfile.mkdtemp(prefix="af-web-"))
    env = tool_env({"PORT": str(port), "HOST": "127.0.0.1", "DATA_DB": str(tmp / "smoke.db")})
    log_path = tmp / "server.log"
    base = f"http://127.0.0.1:{port}"
    shown: list[str] = []
    proc = None
    try:
        with open(log_path, "w", encoding="utf-8") as log_f:
            proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log_f, stderr=subprocess.STDOUT,
                                    creationflags=CREATE_NO_WINDOW)
        deadline = time.time() + wait
        up = False
        while time.time() < deadline:
            if proc.poll() is not None:
                break
            try:
                if _http("GET", base + "/health")[0] == 200:
                    up = True
                    break
            except OSError:
                time.sleep(0.5)
        server_log = _read(log_path)
        if not up:
            return Result(False, f"{label}: server did not answer /health within {wait}s: fix the startup error",
                          tail(server_log), details={"stdout": "\n".join(shown)})

        def step(method, path, body=None):
            code, text = _http(method, base + path, body)
            shown.append(f"$ {method} {path}" + (f" {json.dumps(body)}" if body is not None else "")
                         + f"\n=> {code} {text[:300]}")
            return code, text

        code, page = step("GET", "/")
        if code != 200:
            return Result(False, f"{label}: GET / returned {code}", tail(server_log),
                          details={"stdout": "\n".join(shown)})
        texts = _visible_texts(page)
        if not texts:
            return Result(False, f"{label}: the home page has no visible text (empty screen)",
                          tail(server_log), details={"stdout": "\n".join(shown), "texts": []})
        if step("GET", "/api/items")[0] != 200:
            return Result(False, f"{label}: GET /api/items failed", tail(server_log))
        code, text = step("POST", "/api/items", {"title": "Smoke item", "note": "from appforge"})
        if code != 201:
            return Result(False, f"{label}: POST /api/items returned {code} (expected 201)", tail(server_log),
                          details={"stdout": "\n".join(shown)})
        new_id = json.loads(text)["id"]
        code, listing = step("GET", "/api/items")
        if "Smoke item" not in listing:
            return Result(False, f"{label}: added item is missing from GET /api/items", tail(server_log))
        if "Smoke item" not in _http("GET", base + "/")[1]:
            return Result(False, f"{label}: added item is not shown on the home page", tail(server_log))
        if step("DELETE", f"/api/items/{new_id}")[0] != 204:
            return Result(False, f"{label}: DELETE /api/items/{{id}} did not return 204", tail(server_log))
        if re.search(r"Traceback", server_log):
            return Result(False, f"{label}: the server printed a traceback", tail(server_log),
                          details={"stdout": "\n".join(shown)})
        out = "\n".join(shown)
        return Result(True, f"{label}: home page + API ok ({len(texts)} visible text pieces)", tail(out),
                      details={"stdout": out, "texts": texts, "url": base + "/"})
    finally:
        if proc is not None:
            _kill(proc)
        shutil.rmtree(tmp, ignore_errors=True)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    if not (d / "run.py").exists():
        return Result(False, "smoke: run.py missing (it starts the server)")
    return _probe([PY, str(d / "run.py")], d, "smoke")


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    name, slug = _name_slug(d)
    rc, out = _pip_requirements(d)
    if rc != 0:
        return Result(False, "pip install -r requirements.txt failed (see log)", tail(out),
                      details={"command": slug})
    wi = _wi()
    if wi is None:
        return Result(False, "win_install.py missing: cannot install on Windows", details={"command": slug})
    dest = wi.PROGRAMS / slug
    if opts.get("shortcut", True):
        r = wi.install_app(name, d, "launch.pyw", "python-web")
        if not r.ok:
            return Result(False, f"install failed: {r.summary}", details={"command": slug})
        shortcut = r.details.get("shortcut", "")
    else:
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(d, dest, ignore=shutil.ignore_patterns("__pycache__", ".git", ".appforge"))
        shortcut = "(skipped by opts shortcut=False)"
    if not (dest / "run.py").exists():
        return Result(False, f"install failed: {dest} has no run.py", details={"command": slug})
    shim = wi.install_cli(slug, PY, f'"{dest / "run.py"}"')
    if not shim.ok:
        return Result(False, f"install failed: {shim.summary}", details={"command": slug})
    shim_path = shim.details.get("shim", "")
    return Result(True, f"installed to {dest}; command `{slug}` (runs the server); Start Menu: {shortcut}",
                  tail(out), artifacts=[str(dest), shim_path],
                  details={"command": slug, "install_dir": str(dest), "shim": shim_path,
                           "shortcut": shortcut, "package": slug})


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    name, slug = _name_slug(d)
    wi = _wi()
    if wi is None:
        return Result(False, "win_install.py missing", details={})
    shim = Path(wi.BIN_DIR) / f"{slug}.cmd"
    if not shim.exists():
        return Result(False, f"command shim missing: {shim}", details={"command": slug})
    dest = wi.PROGRAMS / slug
    if not (dest / "run.py").exists():
        return Result(False, f"installed copy missing: {dest}", details={"command": slug})
    res = _probe(["cmd.exe", "/d", "/c", str(shim)], dest, "installed app")
    res.details.update({"command": slug, "shim": str(shim), "install_dir": str(dest)})
    res.summary = f"`{slug}` shim -> {res.summary}"
    return res


def rollback(d: Path, opts: dict) -> Result:
    name, slug = _name_slug(d)
    wi = _wi()
    if wi is None:
        return Result(False, "win_install.py missing: nothing to roll back")
    r1 = wi.uninstall_app(name)
    r2 = wi.uninstall_cli(slug)
    return Result(r1.ok and r2.ok, f"rollback: {r1.summary}; {r2.summary}")


def smells(d: Path) -> Result:
    d = Path(d)
    problems = []
    main_py = _read(d / "app" / "main.py")
    if not main_py:
        problems.append("app/main.py missing: put the FastAPI app object `app` there")
    routes = len(re.findall(r"@app\.(?:get|post|put|delete|patch)\(", main_py))
    if main_py and routes < 2:
        problems.append(f"app/main.py has {routes} route(s): add real routes (page + API)")
    if not (d / "templates" / "index.html").exists():
        problems.append("templates/index.html missing: the home page needs real content")
    else:
        page = _read(d / "templates" / "index.html")
        if len(re.findall(r"<(?:h1|h2|li|button|label)\b", page)) < 2:
            problems.append("templates/index.html has too little UI (need a heading and controls/list)")
    if not (d / "run.py").exists():
        problems.append("run.py missing (starts uvicorn on PORT)")
    for f in [*_files(d, "*.py"), *_files(d, "*.html"), *_files(d, "*.md")]:
        txt = _read(f)
        for word in PLACEHOLDERS:
            if word in txt:
                problems.append(f"{f.relative_to(d)} contains placeholder text '{word}'")
    if problems:
        return Result(False, f"{len(problems)} problem(s) found", "\n".join(problems[:30]))
    return Result(True, "routes, HTML page and placeholder check ok")
