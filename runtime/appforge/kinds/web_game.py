"""web-game kind: HTML5 canvas game (vanilla JS, offline, keyboard + touch). Rules live in game/logic.mjs (pure, node:test).

Checks: node --check on every script, local refs exist, canvas present, node --test (game logic),
headless Edge run: DOM texts, window.__game hook, canvas drawn, canvas changes after start()+step(120),
no JS errors. Install = Edge-free copy + Start Menu/Desktop shortcut via win_install (same as web-app).
Reuses web_app helpers (visible_texts, _local_refs, _js_files, _node_counts, _free_port, _edge, _wi, _app_name).
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from common import Result, run, substitute_tree, names, TEMPLATES, evidence_dir, tail, SKIP_DIRS
import web_app as WA

KIND = "web-game"
DESCRIPTION = "HTML5 canvas game: vanilla JS, offline, keyboard + touch, pure tested logic, window.__game test hook"
LANGUAGES = ["javascript"]
GUIDE = """WEB-GAME PLAYBOOK
Start: appforge new web-game "<Name>" --dir <folder>. You get a working breakout game (paddle, ball, bricks,
levels, 3 lives, score, best score in localStorage, pause on blur). Change it, do not start over.
Layout:
  index.html        HUD labels (Score, Lives, Level, Best) + <canvas id="game"> + #overlay (title/text)
  style.css         looks, dark/light, responsive canvas (aspect 480/640)
  game.js           DOM, drawing, input, loop. Never put game rules here.
  game/logic.mjs    PURE rules: makeBricks, movePaddle, bounceWalls, bouncePaddle, bounceBrick, step, loseLife,
                    nextLevel, scoreForBrick. No DOM, no Math.random, so tests are exact.
  game/logic.test.mjs  node:test tests (need >= 5, all pass)
GAME LOOP: game.js runs requestAnimationFrame with a FIXED timestep (1/60 s): tick(STEP) repeated while the
accumulator allows, then draw(). Physics only in tick/logic, drawing only in draw(). Keep dt capped (0.25 s).
INPUT: keydown/keyup for arrows and A/D, Space = action (start/launch/next level), P/Esc = pause.
Pointer events on the canvas for mouse AND touch (touch-action: none in CSS). Pointer x -> paddle x.
HI-DPI: canvas.width = cssWidth * devicePixelRatio; ctx.setTransform scales the 480x640 logical space.
PAUSE: window blur and visibilitychange hidden call setPaused(true). Resume with a tap or Space.
HUD: every number the player must see is a DOM element with a text label (ui: checks read the page text).
TEST HOOK (REQUIRED): game.js sets window.__game = {start(), step(n), pause(), state}. appforge smoke calls
start() then step(120) in headless Edge and checks the canvas pixels changed. Never remove it.
Rules: no CDN, no https:// links, no build step. Every file sits next to index.html (opens from file://).
Never leave placeholder text (Hello World, TODO, Lorem) or an empty canvas.
Check: appforge verify <dir>. Fix every FAIL line, run verify again.
Then: appforge install <dir> (Start Menu + Desktop shortcut, re-checks the installed copy, rolls back on failure).
ANDROID: copy the folder into the android-webview app's assets/www and serve it through WebViewAssetLoader;
ES module scripts do not load from file:// inside a WebView.
"""

BANNED = ["hello world", "todo", "lorem ipsum"]

# Headless Edge over the DevTools protocol. Loads the page, dumps DOM, screenshots before, calls the
# __game hook, screenshots after, reads canvas pixels both times, collects JS errors, writes one JSON file.
CDP_GAME_JS = r"""
import { spawn, execFileSync } from "node:child_process";
import { writeFileSync, mkdirSync } from "node:fs";
const [, , edge, url, port, domOut, beforePng, afterPng, jsonOut, profile] = process.argv;
mkdirSync(profile, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const child = spawn(edge, ["--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
  "--allow-file-access-from-files", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`,
  "--window-size=1280,900", "about:blank"], { stdio: "ignore", windowsHide: true });
const out = { errors: [], hook: false };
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
      return;
    }
    if (m.method === "Runtime.exceptionThrown") {
      const d = m.params.exceptionDetails || {};
      out.errors.push(String((d.exception && d.exception.description) || d.text || "exception").split("\n")[0]);
    }
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") {
      out.errors.push("console.error: " + m.params.args.map((a) => a.value ?? a.description ?? "").join(" ").slice(0, 300));
    }
    if (m.method === "Log.entryAdded" && m.params.entry.level === "error" && !/favicon/i.test(m.params.entry.url || "")) {
      out.errors.push("log: " + String(m.params.entry.text).slice(0, 300));
    }
  };
  const send = (method, params = {}) => new Promise((res, rej) => {
    const id = ++seq; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params }));
  });
  const evalJs = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.text || "evaluate failed");
    return r.result.value;
  };
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Log.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url });
  for (let i = 0; i < 100; i++) {
    try { if ((await evalJs("document.readyState")) === "complete") break; } catch { /* page not ready */ }
    await sleep(150);
  }
  await sleep(1200); // module script runs, first frames drawn
  writeFileSync(domOut, await evalJs("document.documentElement.outerHTML"), "utf-8");
  const pix = `(() => { const c = document.getElementById("game"); if (!c || !c.getContext) return { missing: true };
    const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; const seen = new Set(); let h = 0;
    for (let i = 0; i < d.length; i += 4) { h = (h * 31 + d[i] * 7 + d[i + 1] * 3 + d[i + 2]) | 0;
      if (((i >> 2) % 97) === 0) seen.add((d[i] << 16) | (d[i + 1] << 8) | d[i + 2]); }
    return { w: c.width, h: c.height, hash: h, distinct: seen.size }; })()`;
  out.hook = (await evalJs("typeof window.__game === 'object' && typeof window.__game.step === 'function'")) === true;
  out.before = await evalJs(pix);
  const shot1 = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(beforePng, Buffer.from(shot1.data, "base64"));
  if (out.hook) {
    out.state = await evalJs("(() => { window.__game.start(); return window.__game.step(120); })()");
    await sleep(150);
  }
  out.after = await evalJs(pix);
  const shot2 = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(afterPng, Buffer.from(shot2.data, "base64"));
  writeFileSync(jsonOut, JSON.stringify(out, null, 1), "utf-8");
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


def detect(d: Path) -> int:
    d = Path(d)
    idx = d / "index.html"
    if not idx.is_file():
        return 0
    if "<canvas" not in idx.read_text(encoding="utf-8", errors="replace"):
        return 0
    if (d / "game" / "logic.mjs").is_file() or (d / "logic.mjs").is_file():
        return 85
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    written = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
    return Result(True, f"scaffolded {len(written)} files from templates/{KIND}",
                  artifacts=[str(p) for p in written])


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    idx = d / "index.html"
    if not idx.is_file():
        return Result(False, "index.html missing at project root", artifacts=[])
    text = idx.read_text(encoding="utf-8", errors="replace")
    problems = []
    refs = WA._local_refs(text)
    for ref in refs:
        if re.match(r"(?i)^(https?:)?//", ref):
            problems.append(f"remote URL '{ref}' in index.html: offline game, copy the file into the folder")
        elif not (d / ref).is_file():
            problems.append(f"missing file referenced by index.html: {ref} (create it next to index.html)")
    if "<canvas" not in text:
        problems.append("index.html has no <canvas>: the game needs a canvas element")
    if not (d / "game" / "logic.mjs").is_file():
        problems.append("missing game/logic.mjs (pure game rules belong there)")
    checked = 0
    for f in WA._js_files(d):
        checked += 1
        rc, out = run(["node", "--check", str(f)], cwd=d, timeout=60)
        if rc != 0:
            problems.append(f"syntax error in {f.relative_to(d)}:\n{tail(out, 800)}")
    if problems:
        return Result(False, f"{len(problems)} build problem(s): " + "; ".join(p.splitlines()[0] for p in problems),
                      "\n".join(problems), artifacts=[idx])
    return Result(True, f"index.html ok: {len(refs)} local refs exist, {checked} script(s) parse, canvas present",
                  artifacts=[idx], details={"refs": refs})


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    files = [f for f in WA._js_files(d) if f.name.endswith((".test.mjs", ".test.js"))]
    if not files:
        return Result(False, "no test files: add game/logic.test.mjs with node:test tests",
                      details={"tests": 0})
    rc, out = run(["node", "--test", *[str(f) for f in files]], cwd=d, timeout=300)
    passed, failed = WA._node_counts(out)
    ok = rc == 0 and failed == 0 and passed > 0
    summary = f"{passed} passed, {failed} failed"
    if passed == 0:
        summary += " - 0 tests ran (add node:test cases for the game rules in game/logic.test.mjs)"
    return Result(ok, summary, tail(out), details={"tests": passed})


def _game_check(idx: Path, ev: Path, tag: str) -> Result:
    edge = WA._edge()
    if not edge:
        return Result(False, "Microsoft Edge not found (looked in Program Files and Program Files (x86))")
    ev = Path(ev)
    script = ev / "web-game-cdp.mjs"
    script.write_text(CDP_GAME_JS, encoding="utf-8")
    dom_file = ev / f"web-game-{tag}.html"
    shot_before = ev / f"web-game-{tag}-before.png"
    shot_after = ev / f"web-game-{tag}-after.png"
    out_json = ev / f"web-game-{tag}.json"
    for f in (dom_file, shot_before, shot_after, out_json):
        f.unlink(missing_ok=True)
    port = WA._free_port()
    prof = ev / f"edge-profile-game-{tag}-{port}"
    try:
        rc, out = run(["node", str(script), edge, idx.resolve().as_uri(), str(port), str(dom_file),
                       str(shot_before), str(shot_after), str(out_json), str(prof)], timeout=170)
    finally:
        shutil.rmtree(prof, ignore_errors=True)
    if rc != 0 or not out_json.is_file() or not dom_file.is_file():
        last = (out.strip().splitlines() or ["?"])[-1]
        return Result(False, "headless Edge could not run the game: " + last, tail(out, 2000),
                      details={"texts": [], "stdout": ""})
    data = json.loads(out_json.read_text(encoding="utf-8"))
    dom = dom_file.read_text(encoding="utf-8", errors="replace")
    texts = WA.visible_texts(dom)
    errs = data.get("errors") or []
    before, after = data.get("before") or {}, data.get("after") or {}
    problems = []
    if errs:
        problems.append("JavaScript error in the game: " + " | ".join(errs[:5]) + " (fix game.js / game/logic.mjs)")
    if not texts:
        problems.append("the page shows no visible text (empty app): render the HUD and overlay in index.html")
    if not data.get("hook"):
        problems.append("window.__game hook missing: game.js must set window.__game = {start, step, state}")
    elif before.get("missing"):
        problems.append("no <canvas id=\"game\"> on the page: the game has nothing to draw on")
    elif before.get("distinct", 0) < 2:
        problems.append("canvas is blank before start: draw the field in game.js draw()")
    elif before.get("hash") == after.get("hash"):
        problems.append("canvas did not change after __game.start() + step(120): the game loop does not "
                        "animate (check requestAnimationFrame, tick() and draw())")
    shot_ok = shot_after.is_file()
    details = {"stdout": "\n".join(texts), "texts": texts, "errors": errs,
               "screenshot": str(shot_after) if shot_ok else "",
               "screenshot_before": str(shot_before) if shot_before.is_file() else "",
               "game": data.get("state", {}), "canvas": {"before": before, "after": after}}
    summary = "; ".join(problems) if problems else (
        f"{len(texts)} visible text lines, canvas animates (hash {before.get('hash')} -> {after.get('hash')}), "
        "no JS errors")
    return Result(not problems, summary, "\n".join(texts[:60]), details=details)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    idx = d / "index.html"
    if not idx.is_file():
        return Result(False, "no index.html to run")
    return _game_check(idx, evidence_dir(d), "verify")


def smells(d: Path) -> Result:
    d = Path(d)
    problems = []
    for name in ("index.html", "game.js", "game/logic.mjs", "style.css"):
        if not (d / name).is_file():
            problems.append(f"missing {name}")
    gj = d / "game.js"
    if gj.is_file() and "window.__game" not in gj.read_text(encoding="utf-8", errors="replace"):
        problems.append("game.js has no window.__game test hook")
    for name in ("index.html", "game.js", "game/logic.mjs", "style.css"):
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


def install(d: Path, opts: dict, build_res: Result) -> Result:
    wi = WA._wi()
    if wi is None:
        return Result(False, "win_install module missing: cannot install the game")
    return wi.install_app(WA._app_name(Path(d)), Path(d), "index.html", KIND)


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    wi = WA._wi()
    if wi is None:
        return Result(False, "win_install module missing: cannot check the installed copy")
    idx = wi.PROGRAMS / wi._slug(WA._app_name(d)) / "index.html"
    if not idx.is_file():
        return Result(False, f"installed index.html not found at {idx}")
    r = _game_check(idx, evidence_dir(d), "installed")
    r.details["installed_path"] = str(idx)
    r.summary = "installed copy: " + r.summary
    return r


def rollback(d: Path, opts: dict) -> Result:
    wi = WA._wi()
    if wi is None:
        return Result(False, "win_install module missing: cannot roll back")
    return wi.rollback_app(WA._app_name(Path(d)))
