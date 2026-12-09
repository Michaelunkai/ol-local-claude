"""kind: dotnet-winforms - C# Windows Forms desktop app (.NET 10, code-only UI, xunit tests).

Pipeline: build (Release + win-x64 publish) -> test (dotnet test) -> smoke (launch exe, read real
window texts) -> install (win_install) -> post_install (smoke the installed exe) -> rollback.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from common import Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir, tail, SKIP_DIRS

KIND = "dotnet-winforms"
DESCRIPTION = "C# Windows desktop app (Windows Forms, .NET 10): code-only UI, Core logic, xunit tests"
LANGUAGES = ["csharp"]
GUIDE = """DOTNET-WINFORMS PLAYBOOK (C# Windows desktop app, .NET 10, Windows Forms, code-only UI)
LAYOUT (from `appforge new dotnet-winforms "<Name>"`):
- src/<X>/<X>.csproj         WinExe, UseWindowsForms, Nullable enable. Keep the TargetFramework.
- src/<X>/Program.cs         entry point, runs MainForm. Do not change.
- src/<X>/MainForm.cs        the window, built in code (no .Designer.cs files, no drag-and-drop).
- src/<X>/Core/ItemStore.cs  pure logic + JSON save in %APPDATA%. NO UI types in Core.
- tests/<X>.Tests/           xunit tests that compile Core/ directly. Add tests here.
RULES:
1. Every demand = a visible control with real Text (Label/Button/ListBox item). Set Text AND
   AccessibleName on every control you add, or the smoke check cannot read it.
2. Put logic in Core/ first, test it, then wire the UI. Do not put logic in event handlers.
3. Layout: TableLayoutPanel (page grid, rows AutoSize/Percent), FlowLayoutPanel (button rows).
   Set Dock = DockStyle.Fill on the main child. Never leave the form empty.
4. Event: `btn.Click += (_, _) => DoThing();` then refresh the controls from Core state.
5. No MessageBox.Show in the start path (it blocks the smoke check). No Console output needed.
6. Never placeholder text: no "Hello World", "TODO", "Lorem", "sample".
ADD A SCREEN/CONTROL: new Control in MainForm.BuildUi(), add to _layout, wire event, add Core method + test.
VERIFY: `python appforge.py verify <dir>` (smells, build, test, smoke, demands). Read FAIL lines.
  test must show "Passed: N Failed: 0" with N>=1; smoke needs >=3 visible texts and a live window.
INSTALL: only after verify PASS: `python appforge.py install <dir>`.
PITFALLS: forgot Controls.Add(...) = empty window; wrong TargetFramework vs installed SDK;
  Form.Text unset = no window title match; blocking dialogs freeze the smoke test.
"""

WINDOW_WAIT = 30   # first launch of a fresh publish (AV scan + .NET startup) can exceed 15 s
BUILD_TIMEOUT = 900
EXE_EXT = ".exe"
PLACEHOLDER_WORDS = ("Hello World", "TODO", "Lorem", "Lorem ipsum")

DOTNET_DIR = r"F:\DevKit\sdk\dotnet10"   # intact SDK 10 (system C:\Program Files\dotnet SDK folders are broken)


def _env() -> dict:
    e = tool_env()
    if Path(DOTNET_DIR, "dotnet.exe").exists():
        e["PATH"] = DOTNET_DIR + ";" + e.get("PATH", "")
        e["DOTNET_ROOT"] = DOTNET_DIR
    return e


def _dn(args: list, cwd, timeout: int = BUILD_TIMEOUT):
    exe = str(Path(DOTNET_DIR, "dotnet.exe")) if Path(DOTNET_DIR, "dotnet.exe").exists() else "dotnet"
    return run([exe, *args], cwd=cwd, timeout=timeout, env=_env())


# ---------------------------------------------------------------- helpers
def _csprojs(d: Path):
    for p in Path(d).rglob("*.csproj"):
        if not any(part in SKIP_DIRS for part in p.relative_to(d).parts[:-1]):
            yield p


def _app_csproj(d: Path) -> Path | None:
    """The WinForms/WPF app project (the one that is an exe)."""
    for p in _csprojs(d):
        txt = p.read_text(encoding="utf-8", errors="replace")
        if re.search(r"<UseWindowsForms>\s*true", txt) or re.search(r"<UseWPF>\s*true", txt):
            if re.search(r"<OutputType>\s*WinExe", txt):
                return p
    return None


def _test_csproj(d: Path) -> Path | None:
    for p in _csprojs(d):
        if "Tests" in p.stem or "tests" in [x.lower() for x in p.relative_to(d).parts]:
            return p
    return None


def _app_name(d: Path, opts: dict | None = None) -> str:
    if opts and opts.get("name"):
        return str(opts["name"])
    try:
        meta = json.loads((d / ".appforge.json").read_text(encoding="utf-8"))
        if meta.get("name"):
            return str(meta["name"])
    except Exception:  # noqa: BLE001
        pass
    return d.name


def _title_re(name: str) -> str:
    return ".*" + re.escape(name) + ".*"


def _dotnet_out(rc: int, out: str) -> str:
    return tail(out, 6000)


def _parse_test_counts(out: str) -> tuple[int, int]:
    """Parse 'Passed: N' / 'Failed: N' (xunit/VS summary) or 'Total tests: N' lines. Returns (passed, failed)."""
    passed = failed = -1
    for m in re.finditer(r"Passed:\s*(\d+)", out):
        passed = max(passed, int(m.group(1)))
    for m in re.finditer(r"Failed:\s*(\d+)", out):
        failed = max(failed, int(m.group(1)))
    if passed < 0:
        m = re.search(r"Total tests:\s*(\d+)", out)
        if m:
            passed = int(m.group(1))
    if failed < 0:
        m = re.search(r"(\d+)\s+Failed", out)
        failed = int(m.group(1)) if m else 0
    return max(passed, 0), max(failed, 0)


def _kill_tree(pid: int):
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                       creationflags=0x08000000, timeout=20)
    except Exception:  # noqa: BLE001
        pass


def _uia_texts(win) -> list[str]:
    seen, texts = set(), []
    try:
        cands = [win] + list(win.descendants())
    except Exception:  # noqa: BLE001
        cands = [win]
    for c in cands:
        try:
            t = (c.window_text() or "").strip()
        except Exception:  # noqa: BLE001
            continue
        if t and t not in seen:
            seen.add(t)
            texts.append(t)
    return texts


def _win_install():
    try:
        import win_install  # noqa: PLC0415  (appforge/win_install.py, written by another agent)
        return win_install
    except Exception:  # noqa: BLE001
        return None


def _smoke_exe_fallback(exe: Path, title_re: str, wait: int, ev: Path, label: str) -> Result:
    """Launch exe, read real window texts via pywinauto UIA, screenshot, kill."""
    try:
        from pywinauto import Desktop  # noqa: PLC0415
    except Exception as e:  # noqa: BLE001
        return Result(False, f"{label}: pywinauto missing ({e!r})")
    proc = None
    try:
        proc = subprocess.Popen([str(exe)], cwd=str(exe.parent), env=_env(), creationflags=0x08000000)
        win = Desktop(backend="uia").window(title_re=title_re)
        try:
            win.wait("visible", timeout=wait)
        except Exception as e:  # noqa: BLE001
            crashed = proc.poll() is not None
            msg = (f"{label}: no visible window matching {title_re!r} within {wait}s"
                   f"{' (process exited, code ' + str(proc.returncode) + ')' if crashed else ''}")
            return Result(False, msg, log=repr(e))
        if proc.poll() is not None:
            return Result(False, f"{label}: app crashed/exited (code {proc.returncode}) after showing window")
        texts = _uia_texts(win)
        shot = ev / f"{label}.png"
        try:
            from PIL import ImageGrab  # noqa: PLC0415
            rc = win.rectangle()
            ImageGrab.grab(bbox=(rc.left, rc.top, rc.right, rc.bottom)).save(shot)
            shot_path = str(shot)
        except Exception:  # noqa: BLE001
            shot_path = ""
        pid = proc.pid
        details = {"texts": texts, "screenshot": shot_path, "pid": pid, "window_title": win.window_text()}
        if len(texts) < 3:
            return Result(False, f"{label}: only {len(texts)} visible text(s) - the window is empty",
                          log="texts: " + repr(texts), details=details)
        return Result(True, f"{label}: window '{win.window_text()}' with {len(texts)} texts", details=details)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"{label}: smoke error {e!r}")
    finally:
        if proc is not None and proc.poll() is None:
            _kill_tree(proc.pid)


# ---------------------------------------------------------------- protocol
def detect(d: Path) -> int:
    for p in _csprojs(Path(d)):
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "UseWindowsForms" in txt or "UseWPF" in txt:
            return 70
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        mapping = names(name)
        written = substitute_tree(TEMPLATES / KIND, Path(d), mapping)
        return Result(True, f"scaffolded {len(written)} files for '{name}'",
                      artifacts=[str(p) for p in written])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    app = _app_csproj(d)
    if not app:
        return Result(False, "no WinForms/WPF app .csproj (OutputType WinExe) found under " + str(d))
    x = app.stem
    rc, out = _dn(["build", str(app), "-c", "Release"], cwd=d, timeout=BUILD_TIMEOUT)
    if rc != 0:
        return Result(False, f"dotnet build failed (rc {rc}): see errors below", log=_dotnet_out(rc, out))
    pub = d / "publish"
    rc, out2 = _dn(["publish", str(app), "-c", "Release", "-r", "win-x64",
                    "--self-contained", "false", "-o", str(pub)], cwd=d, timeout=BUILD_TIMEOUT)
    if rc != 0:
        return Result(False, f"dotnet publish failed (rc {rc})", log=_dotnet_out(rc, out + out2))
    exe = pub / (x + EXE_EXT)
    if not exe.exists():
        return Result(False, f"publish produced no {exe.name} in {pub}", log=_dotnet_out(rc, out2))
    return Result(True, f"built + published {exe.name}", log=_dotnet_out(rc, out2), artifacts=[str(exe)])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    tp = _test_csproj(d)
    if not tp:
        return Result(False, "no test project (tests/<X>.Tests/*.csproj) found", details={"tests": 0})
    rc, out = _dn(["test", str(tp), "-c", "Release", "--logger", "console;verbosity=normal"],
                  cwd=d, timeout=BUILD_TIMEOUT)
    passed, failed = _parse_test_counts(out)
    details = {"tests": passed, "failed": failed}
    if rc != 0 or failed > 0:
        return Result(False, f"tests FAILED: Passed: {passed} Failed: {failed} (rc {rc})",
                      log=_dotnet_out(rc, out), details=details)
    if passed == 0:
        return Result(False, "0 tests ran - add real tests in tests/", log=_dotnet_out(rc, out), details=details)
    return Result(True, f"Passed: {passed} Failed: {failed}", log=tail(out, 1500), details=details)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    exe = next((Path(a) for a in build_res.artifacts if str(a).lower().endswith(EXE_EXT)), None)
    if not exe or not exe.exists():
        return Result(False, "smoke: no built exe to launch (build first)")
    return _smoke_path(d, exe, _app_name(d, opts), opts, "smoke")


def _smoke_path(d: Path, exe: Path, name: str, opts: dict, label: str) -> Result:
    ev = evidence_dir(d)
    wi = _win_install()
    if wi is not None and hasattr(wi, "smoke_gui"):
        r = None
        for attempt in (1, 2):   # one retry: a cold first start sometimes shows no window in time
            try:
                r = wi.smoke_gui(target=str(exe), title_re=_title_re(name), wait=WINDOW_WAIT)
            except Exception as e:  # noqa: BLE001
                return Result(False, f"{label}: win_install.smoke_gui crashed: {e!r}")
            if getattr(r, "ok", False) and len((getattr(r, "details", None) or {}).get("texts") or []) >= 3:
                break
        det = dict(getattr(r, "details", None) or {}) if not isinstance(r, dict) else dict(r.get("details", r))
        texts = det.get("texts") or []
        ok = bool(getattr(r, "ok", r.get("ok") if isinstance(r, dict) else False))
        if not ok or len(texts) < 3:
            return Result(False, f"{label}: {len(texts)} texts, window check failed: {getattr(r, 'summary', '')}",
                          log=repr(texts), details=det)
        return Result(True, f"{label} (win_install): {len(texts)} texts", details=det)
    return _smoke_exe_fallback(exe, _title_re(name), WINDOW_WAIT, ev, label)


def install(d: Path, opts: dict, build_res: Result) -> Result:
    wi = _win_install()
    if wi is None or not hasattr(wi, "install_app"):
        return Result(False, "win_install module missing")
    d = Path(d)
    name = _app_name(d, opts)
    pub = d / "publish"
    exe_src = next((Path(a) for a in build_res.artifacts if str(a).lower().endswith(EXE_EXT)), None)
    if exe_src is None or not exe_src.exists():
        return Result(False, "install: no built exe (run verify first)")
    try:
        r = wi.install_app(name, pub, exe_src.name, KIND)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install_app crashed: {e!r}")
    ok = bool(getattr(r, "ok", False))
    det = dict(getattr(r, "details", None) or {})
    exe_path = det.get("exe") or det.get("target") or (str(getattr(r, "artifacts", [""])[0]) if getattr(r, "artifacts", None) else "")
    if ok and exe_path:
        (d / ".appforge").mkdir(exist_ok=True)
        (d / ".appforge" / "installed.json").write_text(json.dumps({"exe": exe_path, "name": name}, indent=1),
                                                        encoding="utf-8")
    return Result(ok, getattr(r, "summary", "install_app returned"), log=getattr(r, "log", ""),
                  artifacts=[exe_path] if exe_path else [], details=det)


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    p = d / ".appforge" / "installed.json"
    if not p.exists():
        return Result(False, "post_install: no installed.json (install did not record the exe)")
    meta = json.loads(p.read_text(encoding="utf-8"))
    exe = Path(meta["exe"])
    if not exe.exists():
        return Result(False, f"post_install: installed exe missing: {exe}")
    name = meta.get("name") or _app_name(d, opts)
    return _smoke_path(d, exe, name, opts, "post-install")


def rollback(d: Path, opts: dict) -> Result:
    wi = _win_install()
    if wi is None or not hasattr(wi, "rollback_app"):
        return Result(False, "win_install module missing")
    name = _app_name(Path(d), opts)
    try:
        return wi.rollback_app(name)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"rollback_app crashed: {e!r}")


def smells(d: Path) -> Result:
    d = Path(d)
    problems = []
    src = d / "src"
    if not src.exists():
        return Result(False, "smells: no src/ folder")
    mf = next(src.rglob("MainForm.cs"), None)
    if mf is None:
        problems.append("no MainForm.cs (the window)")
    else:
        t = mf.read_text(encoding="utf-8", errors="replace")
        n_add = len(re.findall(r"Controls\.Add\(", t))
        if n_add < 3:
            problems.append(f"MainForm adds only {n_add} control(s): the window will look empty")
        if not re.search(r"Text\s*=", t):
            problems.append("MainForm sets no Text: nothing visible to check")
    for f in list(src.rglob("*.cs")) + list(src.rglob("*.xaml")):
        if any(part in SKIP_DIRS for part in f.relative_to(d).parts[:-1]):
            continue
        t = f.read_text(encoding="utf-8", errors="replace")
        for w in PLACEHOLDER_WORDS:
            if w in t:
                problems.append(f"{f.relative_to(d)} contains placeholder '{w}'")
                break
    if problems:
        return Result(False, f"{len(problems)} empty-app smell(s)", log="\n".join(problems))
    return Result(True, "no empty-app smells (window controls present, no placeholders)")
