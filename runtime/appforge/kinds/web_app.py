"""web-app kind: static offline web app (vanilla HTML/CSS/JS + ES modules, no build step, no CDN).

Checks: node --check on every .js/.mjs, every local src/href exists, no remote URLs, node --test,
headless Edge render (text + JS errors + screenshot), install as an Edge app window (Start Menu + Desktop).
"""
from __future__ import annotations

import html
import json
import os
import re
import shutil
from pathlib import Path

from common import Result, run, substitute_tree, names, TEMPLATES, evidence_dir, tail, SKIP_DIRS

KIND = "web-app"
DESCRIPTION = "static offline web app: vanilla HTML/CSS/JS, opens in a browser window (Edge app mode)"
LANGUAGES = ["javascript"]
GUIDE = """WEB-APP PLAYBOOK
Start: appforge new web-app "<Name>" --dir <folder>. You get a working app (add, list, check off,
remove, counter, saved in localStorage, dark/light toggle). Then change it, do not start over.
Layout:
  index.html   structure and EVERY visible label/heading (ui: checks read this text)
  style.css    looks, responsive, dark/light
  app.js       DOM only: read inputs, call logic.mjs, render. Never put rules here.
  logic.mjs    pure functions + storage helpers (unit tested)
  logic.test.mjs  node:test tests (need >= 3, all must pass)
Add a feature: 1) pure function in logic.mjs  2) test in logic.test.mjs  3) wire it in app.js
(read input -> call function -> persist() -> render())  4) visible words in index.html.
Rules: no CDN, no https:// links, no external fonts/scripts, no build step. Serve nothing: the app
opens from file:// so every file must sit next to index.html. Empty states use real words.
Never leave placeholder text (Hello World, TODO, Lorem) or an empty screen.
Check: appforge verify <dir>  (syntax, file refs, node --test, headless Edge render + screenshot,
JS errors from #af-errors fail the check). Fix every FAIL line it prints, run verify again.
Then: appforge install <dir>  (copies to %LOCALAPPDATA%\\Programs\\AppForge\\<slug>, shortcuts in
Start Menu and on the Desktop, re-checks the installed copy, rolls back on failure).
"""

EDGE_CANDIDATES = [
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
]
BANNED = ["hello world", "todo", "lorem ipsum"]
IGNORE = shutil.ignore_patterns(".appforge", ".appforge.json", "DEMANDS.md", "node_modules",
                                "*.test.mjs", "*.test.js", "tests")

# Reads name/dest from env so no quoting problems reach PowerShell.
PS_CREATE = r"""
$ErrorActionPreference = 'Stop'
$sh = New-Object -ComObject WScript.Shell
$edge = $env:AF_EDGE; $url = $env:AF_URL; $dir = $env:AF_DIR; $name = $env:AF_NAME
$folders = @($sh.SpecialFolders('Programs'), $sh.SpecialFolders('Desktop'))
foreach ($f in $folders) {
  $path = Join-Path $f ($name + '.lnk')
  $lnk = $sh.CreateShortcut($path)
  $lnk.TargetPath = $edge
  $lnk.Arguments = '--app=' + $url
  $lnk.WorkingDirectory = $dir
  $lnk.IconLocation = $edge + ',0'
  $lnk.Description = $name
  $lnk.Save()
  Write-Output $path
}
"""

PS_REMOVE = r"""
$ErrorActionPreference = 'Stop'
$sh = New-Object -ComObject WScript.Shell
$name = $env:AF_NAME
foreach ($f in @($sh.SpecialFolders('Programs'), $sh.SpecialFolders('Desktop'))) {
  $path = Join-Path $f ($name + '.lnk')
  if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force; Write-Output "removed $path" }
}
"""


def _edge() -> str | None:
    for p in EDGE_CANDIDATES:
        if Path(p).is_file():
            return p
    return None


def _app_name(d: Path) -> str:
    try:
        return str(json.loads((d / ".appforge.json").read_text(encoding="utf-8")).get("name") or d.name)
    except Exception:  # noqa: BLE001
        return d.name


def _safe_file(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "", name).strip() or "App"


def _dest(d: Path) -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return base / "Programs" / "AppForge" / names(_app_name(d))["__APP_SLUG__"]


def _local_refs(txt: str) -> list[str]:
    out = []
    for m in re.finditer(r"""<(?:script|link|img|a|source|iframe)\b[^>]*?\b(?:src|href)\s*=\s*["']([^"']*)["']""",
                         txt, re.I):
        ref = m.group(1).strip()
        if not ref or re.match(r"(?i)^(data:|mailto:|tel:|javascript:|#)", ref):
            continue
        if re.match(r"(?i)^(https?:)?//", ref):
            out.append(ref)
            continue
        out.append(ref.split("?")[0].split("#")[0])
    return out


def _js_files(d: Path) -> list[Path]:
    return [f for f in list(d.rglob("*.js")) + list(d.rglob("*.mjs"))
            if not any(part in SKIP_DIRS for part in f.relative_to(d).parts)]


def _node_counts(out: str) -> tuple[int, int]:
    passed = max((int(x) for x in re.findall(r"(?m)^\s*(?:# |\u2139 )pass\s+(\d+)", out)), default=0)
    failed = max((int(x) for x in re.findall(r"(?m)^\s*(?:# |\u2139 )fail\s+(\d+)", out)), default=0)
    return passed, failed


def visible_texts(dom: str) -> list[str]:
    m = re.search(r"<body[^>]*>(.*)</body>", dom, re.S | re.I)
    h = m.group(1) if m else dom
    h = re.sub(r'<pre id="af-errors"[^>]*>.*?</pre>', " ", h, flags=re.S | re.I)
    h = re.sub(r"<(script|style|noscript|template)\b[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)
    h = re.sub(r"(?i)</?(p|div|li|ul|ol|h[1-6]|br|header|footer|main|section|label|button|option|form|nav|"
               r"article|aside|table|tr|td|th|select|textarea)\b[^>]*>", "\n", h)
    h = re.sub(r"<[^>]+>", "", h)
    seen, out = set(), []
    for line in html.unescape(h).split("\n"):
        t = re.sub(r"\s+", " ", line).strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _errors(dom: str) -> list[str]:
    m = re.search(r'<pre id="af-errors"[^>]*>(.*?)</pre>', dom, re.S | re.I)
    if not m:
        return []
    text = html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))
    return [x.strip() for x in text.splitlines() if x.strip()]


def detect(d: Path) -> int:
    d = Path(d)
    if not (d / "index.html").is_file():
        return 0
    if (d / "settings.gradle").exists() or (d / "settings.gradle.kts").exists():
        return 0
    pj = d / "package.json"
    if pj.exists():
        try:
            if "bin" in json.loads(pj.read_text(encoding="utf-8")):
                return 0
        except Exception:  # noqa: BLE001
            pass
    return 60


def scaffold(name: str, d: Path, opts: dict) -> Result:
    written = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
    return Result(True, f"scaffolded {len(written)} files from templates/{KIND}",
                  artifacts=[str(p) for p in written])


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    idx = d / "index.html"
    if not idx.is_file():
        return Result(False, "index.html missing at project root", artifacts=[])
    problems = []
    refs = _local_refs(idx.read_text(encoding="utf-8", errors="replace"))
    for ref in refs:
        if re.match(r"(?i)^(https?:)?//", ref):
            problems.append(f"remote URL '{ref}' in index.html: offline app, copy the file into the folder")
        elif not (d / ref).is_file():
            problems.append(f"missing file referenced by index.html: {ref} (create it next to index.html)")
    checked = 0
    for f in _js_files(d):
        checked += 1
        rc, out = run(["node", "--check", str(f)], cwd=d, timeout=60)
        if rc != 0:
            problems.append(f"syntax error in {f.relative_to(d)}:\n{tail(out, 800)}")
    if problems:
        return Result(False, f"{len(problems)} build problem(s): " + "; ".join(p.splitlines()[0] for p in problems),
                      "\n".join(problems), artifacts=[idx])
    return Result(True, f"index.html ok: {len(refs)} local refs exist, {checked} script(s) parse",
                  artifacts=[idx], details={"refs": refs})


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    if not (list(d.glob("*.test.mjs")) or list(d.glob("*.test.js"))):
        return Result(False, "no test files: add logic.test.mjs with node:test tests", details={"tests": 0})
    rc, out = run(["node", "--test"], cwd=d, timeout=300)
    passed, failed = _node_counts(out)
    ok = rc == 0 and failed == 0 and passed > 0
    summary = f"{passed} passed, {failed} failed"
    if passed == 0:
        summary += " - 0 tests ran (add tests that call the logic functions)"
    return Result(ok, summary, tail(out), details={"tests": passed})


# Edge's --dump-dom prints nothing on this PC (msedge is a GUI launcher), so we drive headless Edge
# over the DevTools protocol with Node's built-in WebSocket: load page, wait, dump DOM, screenshot.
CDP_JS = r"""
import { spawn, execFileSync } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";
const [, , edge, url, port, htmlOut, pngOut, profile] = process.argv;
mkdirSync(profile, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const child = spawn(edge, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--allow-file-access-from-files", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  "--window-size=1280,900", "about:blank"], { stdio: "ignore", windowsHide: true });
let code = 0;
try {
  let page = null;
  for (let i = 0; i < 150 && !page; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      page = list.find((t) => t.type === "page") || null;
    } catch { /* browser still starting */ }
    if (!page) await sleep(200);
  }
  if (!page) throw new Error("no DevTools page target from headless Edge");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("DevTools socket error")); });
  let seq = 0; const pending = new Map();
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const p = pending.get(m.id); pending.delete(m.id);
      if (m.error) p.rej(new Error(JSON.stringify(m.error))); else p.res(m.result);
    }
  };
  const send = (method, params = {}) => new Promise((res, rej) => {
    const id = ++seq; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params }));
  });
  const evalJs = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true })).result.value;
  await send("Page.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url });
  for (let i = 0; i < 100; i++) {
    try { if ((await evalJs("document.readyState")) === "complete") break; } catch { /* page not ready */ }
    await sleep(150);
  }
  await sleep(1500); // let module scripts and their event handlers run
  const html = await evalJs("document.documentElement.outerHTML");
  writeFileSync(htmlOut, html, "utf-8");
  const shot = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(pngOut, Buffer.from(shot.data, "base64"));
  try { await Promise.race([send("Browser.close"), sleep(2000)]); } catch { /* closing anyway */ }
  ws.close();
  console.log("CDP_OK");
} catch (e) {
  console.error("CDP_FAIL " + (e && e.message ? e.message : e));
  code = 1;
} finally {
  try { execFileSync("taskkill", ["/PID", String(child.pid), "/T", "/F"], { stdio: "ignore" }); } catch { /* already gone */ }
  process.exit(code);
}
"""


def _free_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _page_check(idx: Path, ev: Path, tag: str) -> Result:
    edge = _edge()
    if not edge:
        return Result(False, "Microsoft Edge not found (looked in Program Files and Program Files (x86))")
    url = idx.resolve().as_uri()
    ev = Path(ev)
    script = ev / "web-cdp.mjs"
    script.write_text(CDP_JS, encoding="utf-8")
    dom_file, shot = ev / f"web-{tag}.html", ev / f"web-{tag}.png"
    for f in (dom_file, shot):
        f.unlink(missing_ok=True)
    port = _free_port()
    # Unique profile per run: reusing one profile makes Edge hand off to an old instance (no DevTools port).
    prof = ev / f"edge-profile-{tag}-{port}"
    try:
        rc, out = run(["node", str(script), edge, url, str(port), str(dom_file), str(shot), str(prof)], timeout=150)
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    if rc != 0 or not dom_file.is_file():
        return Result(False, "headless Edge could not render the page: " + (out.strip().splitlines() or ["?"])[-1],
                      tail(out, 2000), details={"texts": [], "stdout": ""})
    dom = dom_file.read_text(encoding="utf-8", errors="replace")
    errs = _errors(dom)
    texts = visible_texts(dom)
    shot_ok = shot.is_file()
    problems = []
    if errs:
        problems.append("JavaScript error on the page: " + " | ".join(errs[:5]) + " (fix app.js / logic.mjs)")
    if not texts:
        problems.append("the page shows no visible text (empty app): render the UI in index.html / app.js")
    details = {"stdout": "\n".join(texts), "texts": texts, "errors": errs,
               "screenshot": str(shot) if shot_ok else ""}
    summary = "; ".join(problems) if problems else f"{len(texts)} visible text lines rendered" + \
        ("" if shot_ok else " (no screenshot written)")
    return Result(not problems, summary, "\n".join(texts[:60]), details=details)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    idx = d / "index.html"
    if not idx.is_file():
        return Result(False, "no index.html to run")
    return _page_check(idx, evidence_dir(d), "verify")


def smells(d: Path) -> Result:
    d = Path(d)
    problems = []
    for name in ("index.html", "app.js", "logic.mjs", "style.css"):
        if not (d / name).is_file():
            problems.append(f"missing {name}")
    for name in ("index.html", "app.js", "logic.mjs", "style.css"):
        f = d / name
        if f.is_file():
            low = f.read_text(encoding="utf-8", errors="replace").lower()
            for b in BANNED:
                if b in low:
                    problems.append(f"{name} contains '{b}': placeholder text is not allowed")
    idx = d / "index.html"
    if idx.is_file() and not re.search(r"<h1[^>]*>\s*[^<\s][^<]*</h1>", idx.read_text(encoding="utf-8", errors="replace")):
        problems.append("index.html has no <h1> title with real text")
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
    if wi is not None:
        return wi.install_app(_app_name(d), d, "index.html", KIND)
    edge = _edge()
    if not edge:
        return Result(False, "Microsoft Edge not found; cannot create app-mode shortcuts")
    name = _app_name(d)
    dest = _dest(d)
    try:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(d, dest, ignore=IGNORE)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"copy to {dest} failed: {e!r}")
    idx = dest / "index.html"
    if not idx.is_file():
        return Result(False, f"copy did not produce {idx}")
    ps = evidence_dir(d) / "web-shortcuts-create.ps1"
    ps.write_text(PS_CREATE, encoding="utf-8")
    from common import tool_env
    env = tool_env({"AF_EDGE": edge, "AF_URL": idx.as_uri(), "AF_DIR": str(dest),
                    "AF_NAME": _safe_file(name)})
    rc, out = run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ps)],
                  env=env, timeout=120)
    lnks = [x.strip() for x in out.splitlines() if x.strip().lower().endswith(".lnk")]
    if rc != 0 or len(lnks) < 2:
        return Result(False, f"shortcut creation failed (rc {rc})", tail(out, 2000),
                      artifacts=[str(dest)])
    return Result(True, f"installed to {dest}; shortcuts: {' , '.join(lnks)}", tail(out, 1000),
                  artifacts=[str(dest), *lnks], details={"install_dir": str(dest), "shortcuts": lnks})


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    idx = _dest(d) / "index.html"
    if not idx.is_file():
        return Result(False, f"installed index.html not found at {idx}")
    r = _page_check(idx, evidence_dir(d), "installed")
    r.details["installed_path"] = str(idx)
    r.summary = "installed copy: " + r.summary
    return r


def rollback(d: Path, opts: dict) -> Result:
    d = Path(d)
    wi = _wi()
    if wi is not None:
        return wi.rollback_app(_app_name(d))
    dest = _dest(d)
    from common import tool_env
    ps = evidence_dir(d) / "web-shortcuts-remove.ps1"
    ps.write_text(PS_REMOVE, encoding="utf-8")
    rc, out = run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ps)],
                  env=tool_env({"AF_NAME": _safe_file(_app_name(d))}), timeout=120)
    try:
        if dest.exists():
            shutil.rmtree(dest)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"could not remove {dest}: {e!r}", tail(out))
    return Result(rc == 0, f"rolled back: removed {dest} and shortcuts", tail(out))
