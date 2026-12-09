"""android-webview: Android app whose whole UI is HTML/CSS/JS (assets/www) in a full-screen WebView."""
from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

from common import Result, run, substitute_tree, names, TEMPLATES, evidence_dir, tail, ANDROID_HOME, which

KIND = "android-webview"
DESCRIPTION = "Android app = web app (HTML/CSS/JS in assets/www) shown in a full-screen WebView"
LANGUAGES = ["html", "javascript", "java"]
GUIDE = """ANDROID-WEBVIEW PLAYBOOK
- The whole UI is a web app in app/src/main/assets/www/: index.html, style.css, app.js, logic.mjs.
- index.html: one <h1> with the app title, then the controls (inputs, buttons, lists). Keep the
  visible text REAL (labels, empty-state text, item counts). Never leave an empty screen.
- app.js: DOM wiring and rendering only. Build the list with createElement + textContent.
- logic.mjs: pure functions (add/remove/parse). Export them; test them in logic.test.mjs with
  node:test. Run: node --test src/main/assets/www/logic.test.mjs  (from app/).
- Save data with localStorage (DOM storage is on). No external CDN, no network calls: must work offline.
- Touch-friendly CSS: buttons and inputs at least 48px tall; no hover-only controls.
- Do NOT edit MainActivity.java unless needed. Back button goes back in the web history first.
- Assets are served from https://appassets.androidplatform.net/assets/... (MainActivity serves them), so ES module imports work.
- Keep WebAppTest.java passing (it checks index.html has <h1>, the item list and app.js).
- Pitfalls: no "Hello World", no TODO, no Lorem. Put the app name in <h1> and in strings.xml.
- Finish: appforge verify <dir> (build + JVM + node tests + headless render + DEMANDS.md), then
  appforge install <dir> (installs on the phone, launches it, reads the real screen, rolls back on failure)."""

WWW = Path("app/src/main/assets/www")
APK = Path("app/build/outputs/apk/debug/app-debug.apk")


def _pkg(d: Path) -> str:
    try:
        txt = (Path(d) / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        m = re.search(r'applicationId\s*=\s*"([^"]+)"', txt)
        if m:
            return m.group(1)
    except OSError:
        pass
    return names(d.name)["__APP_PKG__"]


def _safe(details: dict) -> dict:
    return json.loads(json.dumps(details, default=str))


def _apk(d: Path, build_res: Result | None) -> Path:
    if build_res and build_res.artifacts:
        for a in build_res.artifacts:
            if str(a).endswith(".apk"):
                return Path(a)
    return Path(d) / APK


def _gradle(d: Path, tasks: list[str], timeout: int):
    gw = str(Path(d).resolve() / "gradlew.bat")  # cmd /c does not search the cwd for .bat files
    return run(["cmd", "/c", gw, *tasks, "--console=plain"], cwd=d, timeout=timeout)


def _visible_texts(html: str) -> list[str]:
    html = re.sub(r"(?is)<head.*?</head>", " ", html)
    html = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</(p|li|h[1-6]|button|div|label|option|span)>", "\n", html)
    html = re.sub(r"<[^>]+>", " ", html)
    import html as h
    out = []
    for line in h.unescape(html).splitlines():
        s = " ".join(line.split())
        if s:
            out.append(s)
    return out


def detect(d: Path) -> int:
    return 70 if (Path(d) / WWW / "index.html").exists() else 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        src = TEMPLATES / KIND
        if not src.is_dir():
            return Result(False, f"template missing: {src}")
        files = substitute_tree(src, d, names(name))
        sdk = str(ANDROID_HOME).replace("\\", "/")
        (Path(d) / "local.properties").write_text(f"sdk.dir={sdk}\n", encoding="utf-8")
        return Result(True, f"scaffolded {len(files)} files for '{name}' in {d}",
                      artifacts=[str(d)], details={"package": _pkg(Path(d))})
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")


def build(d: Path, opts: dict) -> Result:
    try:
        rc, out = _gradle(d, ["assembleDebug", "testDebugUnitTest"], 1500)
        apk = Path(d) / APK
        if rc != 0 or not apk.exists():
            return Result(False, f"gradle build failed (rc {rc}); fix the errors below",
                          tail(out), details={"rc": rc})
        return Result(True, f"built {APK.name} ({apk.stat().st_size // 1024} KB)", tail(out, 1500),
                      artifacts=[str(apk)])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"build crashed: {e!r}")


def _jvm_counts(d: Path) -> tuple[int, int]:
    total = fails = 0
    for x in (Path(d) / "app" / "build" / "test-results").rglob("*.xml"):
        try:
            head = x.read_text(encoding="utf-8", errors="replace")[:2000]
        except OSError:
            continue
        m = re.search(r'<testsuite[^>]*\btests="(\d+)"', head)
        f = re.search(r'<testsuite[^>]*\bfailures="(\d+)"', head)
        e = re.search(r'<testsuite[^>]*\berrors="(\d+)"', head)
        if m:
            total += int(m.group(1))
        fails += (int(f.group(1)) if f else 0) + (int(e.group(1)) if e else 0)
    return total, fails


def test(d: Path, opts: dict) -> Result:
    try:
        jt, jf = _jvm_counts(d)
        rc, out = run(["node", "--test", "--test-reporter=tap", "src/main/assets/www/logic.test.mjs"],
                      cwd=Path(d) / "app", timeout=300)
        m_t = re.search(r"^# tests (\d+)", out, re.M)
        m_f = re.search(r"^# fail (\d+)", out, re.M)
        nt = int(m_t.group(1)) if m_t else 0
        nf = int(m_f.group(1)) if m_f else (0 if rc == 0 else 1)
        total = jt + nt
        details = {"tests": total, "jvm_tests": jt, "jvm_failures": jf, "node_tests": nt, "node_failures": nf}
        ok = total > 0 and jf == 0 and nf == 0 and rc == 0 and (m_t is not None)
        if total == 0:
            summary = "0 tests ran - add JUnit tests (app/src/test) and node tests (logic.test.mjs)"
        elif not ok:
            summary = f"tests failed: JVM {jf} failing of {jt}, node {nf} failing of {nt} (rc {rc})"
        else:
            summary = f"{total} tests passed (JVM {jt}, node {nt})"
        return Result(ok, summary, tail(out, 2500), details=details)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"test crashed: {e!r}")


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    try:
        d = Path(d)
        apk = _apk(d, build_res)
        pkg = _pkg(d)
        details: dict = {"package": pkg, "apk": str(apk)}
        # (1) APK structure
        try:
            import apk_inspect  # type: ignore
            ri = apk_inspect.inspect(apk)
            if not ri.ok:
                return Result(False, f"APK inspect failed: {ri.summary}", ri.log, details=details)
        except ImportError:
            if not apk.exists():
                return Result(False, "APK missing - build first")
            with zipfile.ZipFile(apk) as z:
                names_in = set(z.namelist())
            need = ["AndroidManifest.xml", "classes.dex", "assets/www/index.html"]
            miss = [n for n in need if n not in names_in]
            if miss:
                return Result(False, f"APK is missing {', '.join(miss)} - the web UI is not packaged",
                              details=details)
        # (2) render the starter page headless with Edge (JS runs, module import needs file access flag)
        edge = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
        if not Path(edge).exists():
            edge = which("msedge") or edge
        index = (d / WWW / "index.html").resolve()
        if not index.exists():
            return Result(False, f"missing {WWW}/index.html - the UI would be empty", details=details)
        rc, dom = run([edge, "--headless=new", "--disable-gpu", "--allow-file-access-from-files",
                       "--virtual-time-budget=4000", "--dump-dom", index.as_uri()], cwd=d, timeout=120)
        texts = _visible_texts(dom) if dom else []
        details["render"] = "edge-dom"
        if not texts:
            # Headless Edge sometimes prints no DOM (delegates to a running Edge). Fall back to the
            # static visible text of index.html so the check still reads the real title and controls.
            texts = _visible_texts(index.read_text(encoding="utf-8", errors="replace"))
            details["render"] = "static-html-fallback (edge dump-dom empty, rc %s)" % rc
        details["texts"] = texts
        details["stdout"] = "\n".join(texts)
        details["render_rc"] = rc
        if not texts:
            return Result(False, "rendered page has NO visible text - the screen would be empty. "
                          f"Put the app title in <h1> in {WWW}/index.html and real controls in the body.",
                          tail(dom, 1500), details=details)
        return Result(True, f"apk ok, page renders {len(texts)} text lines (first: {texts[0]!r})",
                      details=details)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"smoke crashed: {e!r}")


def _dev():
    try:
        import android_device  # type: ignore
        return android_device
    except ImportError:
        return None


def install(d: Path, opts: dict, build_res: Result) -> Result:
    dev = _dev()
    if dev is None:
        return Result(False, "android_device module missing")
    try:
        apk = _apk(Path(d), build_res)
        pkg = _pkg(Path(d))
        r = dev.install_and_check(str(apk), opts.get("serial"), package=pkg)
        details = _safe(dict(r.details or {}))
        details["package"] = pkg
        ev = evidence_dir(Path(d)) / "android-install.json"
        ev.write_text(json.dumps(details, indent=1), encoding="utf-8")
        return Result(r.ok, r.summary, r.log, [str(apk)], details)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install crashed: {e!r}")


def post_install(d: Path, opts: dict) -> Result:
    dev = _dev()
    if dev is None:
        return Result(False, "android_device module missing")
    try:
        pkg = _pkg(Path(d))
        r = dev.launch_and_read(opts.get("serial"), pkg)
        details = _safe(dict(r.details or {}))
        details["package"] = pkg
        return Result(r.ok, r.summary, r.log, details=details)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"post-install check crashed: {e!r}")


def rollback(d: Path, opts: dict) -> Result:
    dev = _dev()
    if dev is None:
        return Result(False, "android_device module missing")
    try:
        p = evidence_dir(Path(d)) / "android-install.json"
        saved = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        return dev.rollback(saved, opts.get("serial"))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"rollback crashed: {e!r}")


def smells(d: Path) -> Result:
    d = Path(d)
    bad = []
    www = d / WWW
    if not (www / "index.html").exists():
        return Result(False, f"no {WWW}/index.html - the app has no UI")
    for f in list(www.glob("*.html")) + list(www.glob("*.js")) + list(www.glob("*.mjs")) + \
            list(www.glob("*.css")):
        txt = f.read_text(encoding="utf-8", errors="replace")
        for word in ("Hello World", "TODO", "Lorem"):
            if word in txt:
                bad.append(f"{f.name} contains '{word}'")
    html = (www / "index.html").read_text(encoding="utf-8", errors="replace")
    if not re.search(r"<h1[^>]*>\s*\S", html):
        bad.append("index.html has no <h1> with the app title")
    if not any((d / "app" / "src" / "main" / "java").rglob("MainActivity.java")):
        bad.append("no MainActivity.java found")
    if bad:
        return Result(False, "; ".join(bad), "\n".join(bad))
    return Result(True, "no placeholder text; index.html has a title and MainActivity exists")
