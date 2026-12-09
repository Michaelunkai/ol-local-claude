"""node-server kind: Node.js REST API + web UI (node:http, zero dependencies).

Install = copy to %LOCALAPPDATA%/Programs/AppForge/<slug> + `<slug>` command shim (+ Startup shortcut
when .appforge.json has "autostart": true).
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,
                    count_tests_in_output, tail, which)  # noqa: F401

KIND = "node-server"
DESCRIPTION = "Node.js REST API + web UI (node:http, zero dependencies, JSON file storage, node:test)"
LANGUAGES = ["javascript"]
GUIDE = """NODE-SERVER PLAYBOOK (Node.js REST API + web UI, zero dependencies, node:http)
Layout (created by `appforge new node-server "<Name>"`):
  package.json          "type": "module", scripts.test = "node --test"
  src/server.mjs        ALL server code: routes, validation, JSON storage; exports createServer + start
  public/index.html     the UI served at GET /; calls the API with fetch()
  test/api.test.mjs     node:test; starts the server on port 0 and calls every endpoint
  README.md             endpoint table + "How to extend"
Rules:
- Routes live in route() in src/server.mjs. Check req.method first: wrong method -> 405.
- Status codes: 200 read, 201 created, 204 deleted, 400 bad JSON, 404 unknown id/route, 413 body too
  big, 422 validation (missing/empty field). Errors are JSON: {"error": "clear message"}.
- Validate every request body before you use it. Throw httpError(status, message) - never crash.
- Storage: JSON file at process.env.DATA_FILE (tests use a temp file). Write with saveItems().
- Keep CORS headers on every response (the UI may run on another port).
- Use only node: built-ins. No npm dependencies.
- The UI must show REAL data from the API (list, add, delete) - not a static page.
- Forbidden words anywhere: "Hello World", "TODO", "Lorem".
Add an endpoint = (1) storage function, (2) route branch, (3) validation, (4) one test for success and
one for an error, (5) a line in the README table.
Test style: `import { test, before, after } from 'node:test'; import assert from 'node:assert/strict';`
Run tests: `node --test` (must print "# pass N" with N >= 5 and "# fail 0").
DEMANDS.md examples (out: reads the transcript of real requests, format METHOD PATH -> STATUS;
ui: reads the visible text of GET /; keys are ui, out, run, file, flow, manual only):
  - [ ] Health is up | out: "/health -> 200"
  - [ ] Creates an item | out: "POST /api/items -> 201"
  - [ ] Lists items | out: "GET /api/items -> 200"
  - [ ] UI page has the add button | ui: "Add item"
Run: `node src/server.mjs` (PORT env, default 3000). Data file: DATA_FILE env.
"""

STARTUP_DIR = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / \
    "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
CREATE_NO_WINDOW = 0x08000000
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never use system proxy for localhost
_PLACEHOLDERS = re.compile(r"Hello World|TODO|Lorem")


def _pkg(d: Path) -> dict:
    try:
        return json.loads((Path(d) / "package.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _slug(d: Path) -> str:
    return str(_pkg(d).get("name") or Path(d).name)


def _cfg(d: Path) -> dict:
    try:
        return json.loads((Path(d) / ".appforge.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _program_dir(slug: str) -> Path:
    import win_install as wi
    return wi.PROGRAMS / slug


def detect(d: Path) -> int:
    d = Path(d)
    if not _pkg(d):
        return 0
    if (d / "src" / "server.mjs").exists():
        return 70
    candidates = list(d.glob("*.mjs")) + (list((d / "src").glob("*.mjs")) + list((d / "src").glob("*.js")) if (d / "src").is_dir() else [])
    for f in candidates:
        try:
            if re.search(r"createServer\(|express\(", f.read_text(encoding="utf-8", errors="replace")):
                return 70
        except OSError:
            pass
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        files = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
        return Result(True, f"scaffolded {len(files)} files", artifacts=[str(f) for f in files])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    server = d / "src" / "server.mjs"
    if not server.exists():
        return Result(False, "src/server.mjs is missing - the server entry point must live there")
    if not (d / "public" / "index.html").exists():
        return Result(False, "public/index.html is missing - the UI served at GET / is required")
    files = [f for sub in ("src", "test") if (d / sub).is_dir() for f in sorted((d / sub).rglob("*.mjs"))]
    out, bad = [], 0
    for f in files:
        rc, txt = run(["node", "--check", str(f)], cwd=d, timeout=60)
        if rc != 0:
            bad += 1
            out.append(f"SYNTAX ERROR in {f.relative_to(d)}:\n{txt}")
    if bad:
        return Result(False, f"{bad} file(s) have syntax errors - fix the file named above",
                      log=tail("\n".join(out)))
    return Result(True, f"checked {len(files)} JS files", artifacts=[str(server)])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    rc, txt = run(["node", "--test", "--test-reporter=tap"], cwd=d, timeout=300)
    m_pass = re.search(r"# pass (\d+)", txt)
    m_fail = re.search(r"# fail (\d+)", txt)
    passed = int(m_pass.group(1)) if m_pass else count_tests_in_output(txt)
    failed = int(m_fail.group(1)) if m_fail else (0 if rc == 0 else 1)
    details = {"tests": passed, "failed": failed}
    if passed == 0 or failed > 0 or rc != 0:
        return Result(False, f"tests: {passed} passed, {failed} failed (rc {rc}) - fix the failing test output below",
                      log=tail(txt), details=details)
    return Result(True, f"tests: {passed} passed, 0 failed", log=tail(txt), details=details)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _req(method: str, url: str, body=None, raw=None) -> tuple[int, str]:
    data, headers = None, {}
    if raw is not None:
        data, headers = raw.encode("utf-8"), {"Content-Type": "application/json"}
    elif body is not None:
        data, headers = json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"}
    rq = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with _OPENER.open(rq, timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return 0, f"[connection error: {e!r}]"


def _spawn(argv: list, cwd: Path, port: int, data_file: str, log_path: Path) -> subprocess.Popen:
    env = tool_env({"PORT": str(port), "HOST": "127.0.0.1", "DATA_FILE": data_file})
    logf = open(log_path, "w", encoding="utf-8", errors="replace")
    return subprocess.Popen(argv, cwd=str(cwd), env=env, stdout=logf, stderr=subprocess.STDOUT,
                            creationflags=CREATE_NO_WINDOW if os.name == "nt" else 0)


def _wait_health(base: str, proc: subprocess.Popen, timeout: float = 20.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            return False
        if _req("GET", base + "/health")[0] == 200:
            return True
        time.sleep(0.25)
    return False


def _stop(proc: subprocess.Popen) -> None:
    """Stop only the process tree we started."""
    if proc.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=CREATE_NO_WINDOW)
        else:
            proc.kill()
    try:
        proc.wait(timeout=10)
    except Exception:  # noqa: BLE001
        pass


def _visible_texts(page: str) -> list[str]:
    page = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", page)
    page = re.sub(r"(?s)<[^>]+>", "\n", page)
    return [" ".join(html.unescape(line).split()) for line in page.splitlines() if line.strip()]


def _exercise(base: str, proc: subprocess.Popen) -> tuple[bool, str, list[str], list[str]]:
    """Real requests against a running server. Returns (ok, message, transcript, texts)."""
    transcript: list[str] = []

    def step(method, path, expect, body=None, raw=None):
        if proc.poll() is not None:
            return None, f"server process exited (code {proc.returncode}) during {method} {path}"
        status, text = _req(method, base + path, body=body, raw=raw)
        shown = "(html page)" if "<html" in text.lower() else " ".join(text.split())[:160]
        transcript.append(f"{method} {path} -> {status} {shown}".rstrip())
        if status != expect:
            return None, f"{method} {path} answered {status}, expected {expect} - check the route in src/server.mjs"
        return text, None

    text, err = step("GET", "/health", 200)
    if err:
        return False, err, transcript, []
    _, err = step("GET", "/", 200)
    if err:
        return False, err, transcript, []
    _, err = step("GET", "/api/items", 200)
    if err:
        return False, err, transcript, []
    text, err = step("POST", "/api/items", 201, body={"title": "smoke check"})
    if err:
        return False, err, transcript, []
    try:
        new_id = json.loads(text)["id"]
    except Exception:  # noqa: BLE001
        return False, "POST /api/items did not return the created item as JSON with an id", transcript, []
    text, err = step("GET", "/api/items", 200)
    if err:
        return False, err, transcript, []
    if "smoke check" not in text:
        return False, "GET /api/items does not list the item that POST created - check saveItems/loadItems", transcript, []
    _, err = step("POST", "/api/items", 400, raw="{bad json")
    if err:
        return False, err, transcript, []
    _, err = step("POST", "/api/items", 422, body={"name": "no title"})
    if err:
        return False, err, transcript, []
    _, err = step("DELETE", f"/api/items/{new_id}", 204)
    if err:
        return False, err, transcript, []
    text, err = step("GET", "/api/items", 200)
    if err:
        return False, err, transcript, []
    if "smoke check" in text:
        return False, "DELETE returned 204 but the item is still listed - check deleteItem", transcript, []
    page_text, err = step("GET", "/", 200)
    if err:
        return False, err, transcript, []
    texts = _visible_texts(page_text or "")
    return True, "all routes answered with the expected status codes", transcript, texts


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    node = which("node")
    if not node:
        return Result(False, "node is not on PATH - install Node.js")
    server = d / "src" / "server.mjs"
    if not server.exists():
        return Result(False, "src/server.mjs is missing")
    tmp = Path(tempfile.mkdtemp(prefix="nodeserver-smoke-"))
    log = tmp / "server.log"
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    proc = _spawn([node, str(server)], d, port, str(tmp / "items.json"), log)
    try:
        if not _wait_health(base, proc):
            crashed = proc.poll() is not None
            return Result(False, "server " + ("crashed on start" if crashed else "did not answer /health within 20s"),
                          log=tail(log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""))
        ok, msg, transcript, texts = _exercise(base, proc)
        stdout = "\n".join(transcript)
        try:
            (evidence_dir(d) / "smoke-transcript.txt").write_text(stdout, encoding="utf-8")
        except OSError:
            pass
        if proc.poll() is not None:
            msg = f"server crashed (code {proc.returncode}) - see log"
            ok = False
        if not ok:
            return Result(False, msg, log=tail("\n".join(transcript)), details={"stdout": stdout})
        return Result(True, f"REST routes and UI answered: {msg}", log=tail(stdout),
                      details={"stdout": stdout, "texts": texts})
    finally:
        _stop(proc)
        shutil.rmtree(tmp, ignore_errors=True)


def install(d: Path, opts: dict, build_res: Result) -> Result:
    try:
        import win_install as wi
    except Exception as e:  # noqa: BLE001
        return Result(False, f"win_install helper missing: {e!r}")
    d = Path(d)
    node = which("node")
    if not node:
        return Result(False, "node is not on PATH - install Node.js")
    slug = _slug(d)
    target = wi.PROGRAMS / slug
    try:
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(d, target, ignore=shutil.ignore_patterns(".appforge", "node_modules", ".git", "__pycache__"))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"copy to {target} failed: {e!r}")
    server = target / "src" / "server.mjs"
    shim = wi.install_cli(slug, node, f'"{server}"')
    if not shim.ok:
        return Result(False, shim.summary)
    notes = [shim.summary, f"installed to {target}"]
    if _cfg(d).get("autostart") is True:
        lnk = STARTUP_DIR / f"{slug}.lnk"
        err = wi._make_lnk(lnk, node, f'"{server}"', str(target), None)
        if err:
            return Result(False, err)
        notes.append(f"autostart shortcut: {lnk}")
    return Result(True, f"installed `{slug}` command (PORT env, default 3000)", log=tail("\n".join(notes)),
                  artifacts=[str(target), str(shim.details.get("shim", ""))])


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    try:
        import win_install as wi
    except Exception as e:  # noqa: BLE001
        return Result(False, f"win_install helper missing: {e!r}")
    slug = _slug(d)
    shim = wi.BIN_DIR / f"{slug}.cmd"
    if not shim.exists():
        return Result(False, f"command shim {shim} not found - install did not create it")
    tmp = Path(tempfile.mkdtemp(prefix="nodeserver-post-"))
    log = tmp / "server.log"
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    proc = _spawn(["cmd", "/c", str(shim)], tmp, port, str(tmp / "items.json"), log)
    try:
        if not _wait_health(base, proc):
            return Result(False, f"installed `{slug}` did not answer /health on port {port} within 20s",
                          log=tail(log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""),
                          details={"installed": True})
        ok, msg, transcript, texts = _exercise(base, proc)
        stdout = "\n".join(transcript)
        if not ok:
            return Result(False, f"installed copy failed: {msg}", log=tail(stdout),
                          details={"stdout": stdout, "installed": True})
        return Result(True, f"installed `{slug}` serves the REST API and UI", log=tail(stdout),
                      details={"stdout": stdout, "texts": texts, "installed": True, "package": slug,
                               "artifacts": [str(shim)]})
    finally:
        _stop(proc)
        shutil.rmtree(tmp, ignore_errors=True)


def rollback(d: Path, opts: dict) -> Result:
    try:
        import win_install as wi
    except Exception as e:  # noqa: BLE001
        return Result(False, f"win_install helper missing: {e!r}")
    slug = _slug(Path(d))
    notes = []
    r = wi.uninstall_cli(slug)
    notes.append(r.summary)
    target = wi.PROGRAMS / slug
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    lnk = STARTUP_DIR / f"{slug}.lnk"
    if lnk.exists():
        lnk.unlink()
        notes.append(f"removed {lnk}")
    gone = not target.exists()
    return Result(r.ok and gone, "; ".join(notes) + f"; install dir removed: {gone}")


def smells(d: Path) -> Result:
    d = Path(d)
    hits = []
    for f in [*(d / "src").glob("*.mjs"), *(d / "public").glob("*.html"), d / "README.md"] \
            if (d / "src").is_dir() else []:
        if f.exists():
            for m in _PLACEHOLDERS.finditer(f.read_text(encoding="utf-8", errors="replace")):
                hits.append(f"{f.relative_to(d)}: '{m.group(0)}'")
    if hits:
        return Result(False, "placeholder text left in the app: " + "; ".join(hits[:5]),
                      log="Replace placeholder text with real code or UI text.")
    return Result(True, "no placeholder text")
