"""kind electron-app: Windows desktop app built with Electron (HTML/CSS/JS UI in a native window).

Checks: npm install (build) + node --check, node --test (logic), launch Electron with a DevTools port and
a throwaway user-data dir, read the visible text + JS/console errors over CDP, screenshot, kill the tree.
Install: copy the project (with node_modules) to %LOCALAPPDATA%/Programs/AppForge/<slug>, then Start Menu +
Desktop shortcuts to node_modules/electron/dist/electron.exe with the app folder as argument.
"""
from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import sys
import traceback
from pathlib import Path

from common import Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir, tail

KIND = "electron-app"
DESCRIPTION = "Windows desktop app with Electron: HTML/CSS/JS window, npm build, Start Menu install"
LANGUAGES = ["javascript"]
GUIDE = """ELECTRON-APP PLAYBOOK (Windows desktop, HTML/CSS/JS in a native window)
Start: appforge new electron-app "<Name>" --dir <folder>. You get a working list app (add, check off,
remove, counter, saved to items.json through IPC). Change it, do not start over.
Layout:
  main.js       main process: BrowserWindow + ipcMain handlers (file access lives here ONLY)
  preload.js    contextBridge: exposes window.api (the only bridge from page to main)
  index.html    structure + EVERY visible label/heading (ui: checks read this text)
  style.css     looks, responsive
  app.js        renderer DOM only: read inputs, call logic.mjs, call window.api, render
  logic.mjs     pure rules (ES module), unit tested
  logic.test.mjs  node:test tests (need >= 3, all must pass)
Add a feature: 1) pure function in logic.mjs  2) test in logic.test.mjs  3) wire it in app.js
(read input -> call function -> persist(next) -> render) 4) visible words in index.html.
Need new disk data or OS access? Add ipcMain.handle in main.js AND expose it in preload.js. Never
enable nodeIntegration; keep contextIsolation true and sandbox true.
Install needs the Electron binary: npm install downloads it (node_modules/electron/dist/electron.exe).
NEVER: no Hello World, no TODO/Lorem, no console-only output: the window must show real text.
FINISH: appforge verify <dir> until PASS, then appforge install <dir>."""

CREATE_NO_WINDOW = 0x08000000
ELECTRON_REL = "node_modules/electron/dist/electron.exe"
JS_SOURCES = ("main.js", "preload.js", "app.js", "logic.mjs")
REQUIRED = ("package.json", "main.js", "preload.js", "index.html", "app.js", "logic.mjs", "style.css")
BANNED = ("hello world", "todo", "lorem")
_SKIP = {".appforge", "node_modules", ".git"}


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
    pj = Path(d) / "package.json"
    if not pj.is_file():
        return 0
    data = _read_json(pj)
    if not isinstance(data, dict):
        return 0
    deps = {}
    deps.update(data.get("dependencies") or {})
    deps.update(data.get("devDependencies") or {})
    return 80 if "electron" in deps else 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        written = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
        return Result(True, f"scaffolded {len(written)} files (electron-app)",
                      artifacts=[str(Path(d) / "main.js")])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(traceback.format_exc()))


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    if not (d / "package.json").is_file():
        return Result(False, "package.json missing - run appforge new electron-app")
    rc, out = run(["cmd", "/c", "npm", "install", "--no-audit", "--no-fund"], cwd=d, timeout=1200)
    if rc != 0:
        return Result(False, f"npm install failed (rc {rc}): read the log - network, package or electron download error",
                      tail(out))
    if not (d / ELECTRON_REL).is_file() and (d / "node_modules/electron/install.js").is_file():
        # electron's postinstall download is flaky: run its installer directly once more
        rc3, o3 = run(["node", "node_modules/electron/install.js"], cwd=d, timeout=1200)
        out += f"\n[appforge] retry electron install.js rc={rc3}\n" + o3
    if not (d / ELECTRON_REL).is_file():
        return Result(False, f"{ELECTRON_REL} missing after npm install and retry - electron binary did not "
                             "download (network/proxy?); see log", tail(out))
    errs = []
    for f in JS_SOURCES:
        p = d / f
        if not p.is_file():
            errs.append(f"missing {f}")
            continue
        rc2, o2 = run(["node", "--check", str(p)], cwd=d)
        if rc2 != 0:
            errs.append(f"{f}: {tail(o2, 600)}")
    if errs:
        return Result(False, "syntax check failed: " + " | ".join(errs)[:1500], tail("\n".join(errs), 3000))
    return Result(True, "npm install ok; electron binary present; sources compile", tail(out, 1500),
                  artifacts=[str(d)])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    if not (list(d.glob("*.test.mjs")) or list(d.glob("*.test.js"))):
        return Result(False, "no test files: add logic.test.mjs with node:test tests", details={"tests": 0})
    rc, out = run(["node", "--test"], cwd=d, timeout=300)
    # node 22+ spec reporter prints "ℹ pass N"; TAP prints "# pass N": accept both
    m_pass = re.search(r"^(?:# |ℹ )pass (\d+)", out, re.M)
    m_fail = re.search(r"^(?:# |ℹ )fail (\d+)", out, re.M)
    passed = int(m_pass.group(1)) if m_pass else 0
    failed = int(m_fail.group(1)) if m_fail else 0
    ok = rc == 0 and failed == 0 and passed > 0
    summary = f"{passed} passed, {failed} failed"
    if passed == 0:
        summary += " - 0 tests ran (add tests that call the logic.mjs functions)"
    return Result(ok, summary, tail(out), details={"tests": passed})


# Node script: attaches to Electron's DevTools page, records exceptions and console errors,
# reloads once so first-load errors are caught, reads body text and takes a screenshot.
CDP_JS = r"""
import { writeFileSync } from "node:fs";
const [, , port, pngOut, jsonOut] = process.argv;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const out = { texts: [], title: "", url: "", errors: [], error: "" };
const finish = (code) => { writeFileSync(jsonOut, JSON.stringify(out), "utf-8"); process.exit(code); };
try {
  let page = null;
  for (let i = 0; i < 300 && !page; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
      page = list.find((t) => t.type === "page" && /^(file|https?):/.test(t.url || "")) || null;
    } catch { /* electron still starting */ }
    if (!page) await sleep(200);
  }
  if (!page) throw new Error("no window page from Electron DevTools (app did not open a window)");
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("DevTools socket error")); });
  let seq = 0; const pending = new Map();
  ws.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const p = pending.get(m.id); pending.delete(m.id);
      if (m.error) p.rej(new Error(JSON.stringify(m.error))); else p.res(m.result);
      return;
    }
    if (m.method === "Runtime.exceptionThrown") {
      const d = m.params.exceptionDetails || {};
      out.errors.push(String((d.exception && d.exception.description) || d.text || "exception").split("\n")[0]);
    } else if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") {
      out.errors.push(m.params.args.map((a) => String(a.value ?? a.description ?? "")).join(" "));
    } else if (m.method === "Log.entryAdded" && m.params.entry.level === "error") {
      out.errors.push(m.params.entry.text);
    }
  };
  const send = (method, params = {}) => new Promise((res, rej) => {
    const id = ++seq; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params }));
  });
  const evalJs = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true })).result.value;
  await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable");
  await send("Page.reload", { ignoreCache: true });
  for (let i = 0; i < 100; i++) {
    await sleep(200);
    try { if ((await evalJs("document.readyState")) === "complete") break; } catch { /* reloading */ }
  }
  await sleep(1200); // module scripts + first render
  out.url = String(await evalJs("location.href"));
  out.title = String(await evalJs("document.title"));
  const body = String(await evalJs('document.body ? document.body.innerText : ""'));
  out.texts = body.split("\n").map((s) => s.trim()).filter(Boolean);
  const shot = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(pngOut, Buffer.from(shot.data, "base64"));
  ws.close();
  finish(0);
} catch (e) {
  out.error = e && e.message ? e.message : String(e);
  finish(1);
}
"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _kill_tree(proc: subprocess.Popen):
    try:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, timeout=30)
    except Exception:  # noqa: BLE001
        pass
    try:
        proc.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass


def _cdp_check(app_dir: Path, ev: Path, tag: str, wait_s: int = 60) -> Result:
    """Launch Electron on app_dir, read the real window over DevTools, then kill the process tree."""
    app_dir, ev = Path(app_dir).resolve(), Path(ev)
    exe = app_dir / ELECTRON_REL
    if not exe.is_file():
        return Result(False, f"electron binary missing at {exe} - run build (npm install) first")
    script = ev / "electron-cdp.mjs"
    script.write_text(CDP_JS, encoding="utf-8")
    out_json, shot = ev / f"electron-{tag}.json", ev / f"electron-{tag}.png"
    err_path = ev / f"electron-{tag}-stderr.txt"
    for f in (out_json, shot):
        f.unlink(missing_ok=True)
    port = _free_port()
    prof = ev / f"user-data-{tag}-{port}"          # throwaway profile: no single-instance clash
    errf = open(err_path, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen([str(exe), f"--remote-debugging-port={port}", f"--user-data-dir={prof}",
                             "--disable-gpu", str(app_dir)],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=errf,
                            env=tool_env(), creationflags=CREATE_NO_WINDOW)
    try:
        rc, cdp_out = run(["node", str(script), str(port), str(shot), str(out_json)], cwd=ev,
                          timeout=wait_s + 60)
        died = proc.poll() is not None
    finally:
        _kill_tree(proc)
        errf.close()
        shutil.rmtree(prof, ignore_errors=True)
    stderr = err_path.read_text(encoding="utf-8", errors="replace") if err_path.exists() else ""
    data = _read_json(out_json)
    det = {"stdout": "", "texts": [], "errors": [], "screenshot": "", "window_via": "electron-cdp",
           "app": str(app_dir)}
    if data is None:
        why = " - app crashed on start" if died else ""
        return Result(False, "electron window could not be read over DevTools" + why + " (see log)",
                      tail(cdp_out + "\n" + stderr, 4000), details=det)
    texts = [t for t in (data.get("texts") or []) if t]
    errs = [e for e in (data.get("errors") or []) if e]
    det.update({"texts": texts, "errors": errs, "title": data.get("title", ""),
                "screenshot": str(shot) if shot.is_file() else "", "stdout": "\n".join(texts)})
    problems = []
    if data.get("error"):
        problems.append(f"could not read the window: {data['error']}")
    if errs:
        problems.append("JavaScript error in the window: " + " | ".join(errs[:5])
                        + " (fix app.js / logic.mjs / index.html)")
    if "Uncaught" in stderr or "UnhandledPromiseRejection" in stderr:
        problems.append("main process error (see stderr): fix main.js / preload.js")
    if not texts:
        problems.append("the window shows no text (empty app): render the UI in index.html / app.js")
    if died and not problems:
        problems.append("electron exited right after the window was read: check main.js quit logic")
    summary = "; ".join(problems) if problems else \
        f"{len(texts)} visible text lines rendered in the Electron window"
    return Result(not problems, summary, tail("\n".join(texts[:60]) + "\n" + stderr, 4000), details=det)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    if not (d / "index.html").is_file():
        return Result(False, "no index.html to show")
    return _cdp_check(d, evidence_dir(d), "verify")


def smells(d: Path) -> Result:
    d = Path(d)
    problems = []
    for name in REQUIRED:
        if not (d / name).is_file():
            problems.append(f"missing {name}")
    for name in REQUIRED:
        f = d / name
        if f.is_file():
            low = f.read_text(encoding="utf-8", errors="replace").lower()
            for b in BANNED:
                if b in low:
                    problems.append(f"{name} contains '{b}': placeholder text is not allowed")
    main = d / "main.js"
    if main.is_file():
        txt = main.read_text(encoding="utf-8", errors="replace")
        if "BrowserWindow" not in txt:
            problems.append("main.js creates no BrowserWindow")
        if re.search(r"nodeIntegration\s*:\s*true", txt):
            problems.append("main.js sets nodeIntegration: true - keep it false, use preload.js + contextBridge")
        if re.search(r"contextIsolation\s*:\s*false", txt):
            problems.append("main.js sets contextIsolation: false - keep it true")
    idx = d / "index.html"
    if idx.is_file() and not re.search(r"<h1[^>]*>\s*[^<\s][^<]*</h1>", idx.read_text(encoding="utf-8", errors="replace")):
        problems.append("index.html has no <h1> title with real text")
    return Result(not problems, "; ".join(problems) if problems else "no empty/placeholder smells",
                  "\n".join(problems))


def _wi():
    try:
        import win_install  # noqa: WPS433
        return win_install
    except Exception:  # noqa: BLE001
        return None


def install(d: Path, opts: dict, build_res: Result) -> Result:
    wi = _wi()
    if wi is None:
        return Result(False, "win_install module missing")
    d = Path(d)
    name = _app_name(d)
    dest = wi.PROGRAMS / names(name)["__APP_SLUG__"]
    try:
        r = wi.install_app(name, d, ELECTRON_REL, KIND, args=f'"{dest}"')
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install crashed: {e!r}", tail(traceback.format_exc()))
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
    if not (Path(inst) / ELECTRON_REL).is_file():
        return Result(False, f"installed electron binary missing: {Path(inst) / ELECTRON_REL}")
    r = _cdp_check(Path(inst), evidence_dir(d), "installed")
    r.summary = "installed copy: " + r.summary
    return r


def rollback(d: Path, opts: dict) -> Result:
    wi = _wi()
    if wi is None:
        return Result(False, "win_install module missing")
    return wi.rollback_app(_app_name(Path(d)))
