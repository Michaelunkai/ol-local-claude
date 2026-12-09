"""kind python-gui: tkinter desktop app on Windows (pythonw). Stdlib + optional pywinauto/PIL."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,
                    count_tests_in_output, tail)

KIND = "python-gui"
DESCRIPTION = "Windows desktop app in Python tkinter (or pygame); GUI smoke, Start Menu install"
LANGUAGES = ["python"]
GUIDE = """python-gui playbook (tkinter, Windows):
LAYOUT: one ttk.Frame subclass per screen; grid() everywhere; header Label with the app name.
  Every input has a Label; every action is a Button with text. Entry point: app.pyw (or .appforge.json "entry").
LOGIC: rules in plain classes/functions, tested with unittest in tests/ (>=3 tests, real asserts).
  Persist data as JSON in %APPDATA%/<slug>/. Tests use temp dirs.
DEMANDS: each user demand = a visible widget text, e.g. Button text "Add" -> DEMANDS ui: "Add".
  appforge reads the real widget texts of the running window (Label/Button/Entry/Listbox/Treeview/
  Canvas/menu text, window title). Need >=2 texts beyond the title, or the window is EMPTY.
NEVER: block mainloop (no sleep loops), no print-only apps, no 'Hello World', no TODO/Lorem.
  A pygame app has no Tk texts: its window screenshot must be non-blank.
PITFALLS: Tk entry values are strings (strip them); Listbox index comes from curselection();
  catch OSError when saving; a crash before the window shows prints a traceback (smoke shows it).
FINISH: appforge verify <dir> until PASS, then appforge install <dir>."""

_SKIP = {".appforge", "__pycache__", "tests", "build", "dist", ".git", ".venv", "venv"}
_GUI_RX = re.compile(r"(import\s+tkinter|from\s+tkinter|PySide6|PyQt[56])")
_LOOP_RX = re.compile(r"(\.mainloop\(|\.exec\(|exec_\()")
_PYGAME_RX = re.compile(r"^\s*(import\s+pygame|from\s+pygame)", re.M)
_SMELL_RX = re.compile(r"Hello World|\bTODO\b|Lorem", re.IGNORECASE)
_CHROME = {"System", "Minimize", "Maximize", "Restore", "Close", "Help", ""}

# Bootstrap run with python.exe: patches Tk mainloop, dumps every widget's visible text
# ~1.5 s after the window loop starts, then runs the real entry script untouched.
BOOT = r'''
import json, os, runpy, sys
import tkinter as tk
from tkinter import ttk

PROBE = os.environ.get("APPFORGE_PROBE")
ENTRY = os.environ.get("APPFORGE_ENTRY")
_state = {"started": False}


def _cfg(w, key):
    try:
        return str(w.cget(key))
    except Exception:
        return ""


def _text_of(w, root, out):
    keys = set(w.keys()) if hasattr(w, "keys") else set()
    if "text" in keys:
        out.append(_cfg(w, "text"))
    if "textvariable" in keys and _cfg(w, "textvariable"):
        try:
            out.append(str(root.getvar(_cfg(w, "textvariable"))))
        except Exception:
            pass
    if isinstance(w, (tk.Entry, ttk.Entry, tk.Spinbox, ttk.Spinbox, ttk.Combobox)):
        try:
            out.append(str(w.get()))
        except Exception:
            pass
    if isinstance(w, tk.Text):
        try:
            out.append(w.get("1.0", "end"))
        except Exception:
            pass
    if isinstance(w, tk.Listbox):
        try:
            out.extend(str(x) for x in w.get(0, "end"))
        except Exception:
            pass
    if isinstance(w, ttk.Treeview):
        try:
            cols = w.cget("columns")
            cols = cols.split() if isinstance(cols, str) else list(cols or ())
            for c in ["#0"] + [str(c) for c in cols]:
                out.append(str(w.heading(c, "text")))
            for item in w.get_children(""):
                out.append(str(w.item(item, "text")))
                for v in (w.item(item, "values") or ()):
                    out.append(str(v))
        except Exception:
            pass
    if isinstance(w, tk.Canvas):
        try:
            for it in w.find_all():
                if w.type(it) == "text":
                    out.append(str(w.itemcget(it, "text")))
        except Exception:
            pass
    if isinstance(w, tk.Menu):
        try:
            last = w.index("end")
            for i in range(0, (last or -1) + 1):
                try:
                    out.append(str(w.entrycget(i, "label")))
                except Exception:
                    pass
        except Exception:
            pass


def _walk(w, root, out):
    if isinstance(w, (tk.Tk, tk.Toplevel)):
        try:
            out.append(str(w.title()))
        except Exception:
            pass
    _text_of(w, root, out)
    for c in w.winfo_children():
        _walk(c, root, out)


def _dump(root):
    out, err = [], ""
    try:
        _walk(root, root, out)
    except Exception as e:
        err = repr(e)
    seen = []
    for t in out:
        t = str(t).strip()
        if t and t not in seen:
            seen.append(t)
    try:
        title = str(root.title())
    except Exception:
        title = ""
    tmp = PROBE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"texts": seen, "title": title, "error": err}, f)
    os.replace(tmp, PROBE)


_orig_mainloop = tk.Misc.mainloop


def _patched_mainloop(self, n=0):
    if PROBE and not _state["started"]:
        _state["started"] = True
        root = self._root()
        root.after(1500, lambda: _dump(root))
    return _orig_mainloop(self, n)


tk.Misc.mainloop = _patched_mainloop

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(ENTRY))
    sys.argv = [ENTRY]
    runpy.run_path(ENTRY, run_name="__main__")
'''


def _py_files(d: Path):
    for f in Path(d).rglob("*"):
        if f.suffix.lower() in (".py", ".pyw") and f.is_file():
            rel = f.relative_to(d).parts
            if not any(p in _SKIP for p in rel[:-1]):
                yield f


def _meta(d: Path) -> dict:
    try:
        return json.loads((d / ".appforge.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _app_name(d: Path) -> str:
    return _meta(d).get("name") or Path(d).name


def _entry(d: Path) -> Path:
    d = Path(d)
    e = _meta(d).get("entry")
    if e and (d / e).exists():
        return d / e
    if (d / "app.pyw").exists():
        return d / "app.pyw"
    for c in ("main.py", "app.py"):
        p = d / c
        if p.exists() and _LOOP_RX.search(p.read_text(encoding="utf-8", errors="replace")):
            return p
    return d / "app.pyw"


def detect(d: Path) -> int:
    for f in _py_files(Path(d)):
        txt = f.read_text(encoding="utf-8", errors="replace")
        if (_GUI_RX.search(txt) and _LOOP_RX.search(txt)) or _PYGAME_RX.search(txt):
            return 60
    return 0


def _fix_pyw_tokens(d: Path, mapping: dict):
    # common.substitute_tree only substitutes TEXT_EXT files and .pyw is not in it.
    for f in Path(d).rglob("*.pyw"):
        txt = f.read_text(encoding="utf-8")
        for k, v in mapping.items():
            txt = txt.replace(k, v)
        f.write_text(txt, encoding="utf-8", newline="")


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        mapping = names(name)
        written = substitute_tree(TEMPLATES / KIND, Path(d), mapping)
        _fix_pyw_tokens(Path(d), mapping)
        return Result(True, f"scaffolded {len(written)} files (python-gui)",
                      artifacts=[str(Path(d) / "app.pyw")])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(traceback.format_exc()))


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    entry = _entry(d)
    if not entry.exists():
        return Result(False, f"{entry.name} missing - run appforge new python-gui")
    rc, out = run([sys.executable, "-m", "compileall", "-q", "."], cwd=d)
    if rc != 0:
        return Result(False, "compileall failed (syntax error)", tail(out))
    rc2, out2 = run([sys.executable, "-m", "py_compile", entry.name], cwd=entry.parent)
    if rc2 != 0:
        return Result(False, f"{entry.name} does not compile", tail(out2))
    return Result(True, f"compiled python sources incl. {entry.name}", tail(out + out2),
                  artifacts=[str(entry)])


def test(d: Path, opts: dict) -> Result:
    rc, out = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=Path(d))
    n = count_tests_in_output(out)
    if rc != 0:
        return Result(False, f"unit tests failed (rc {rc})", tail(out), details={"tests": n})
    if n == 0:
        return Result(False, "0 tests ran - add tests in tests/", tail(out), details={"tests": 0})
    return Result(True, f"{n} unit tests passed", tail(out), details={"tests": n})


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _run_tk_probe(entry: Path, ev: Path, wait: int):
    """Launch entry through the bootstrap with python.exe; read the real widget texts."""
    boot = ev / "tkprobe.py"
    boot.write_text(BOOT, encoding="utf-8")
    probe = ev / "widgets.json"
    probe.unlink(missing_ok=True)
    err_path = ev / "smoke-stderr.txt"
    env = tool_env({"APPFORGE_PROBE": str(probe), "APPFORGE_ENTRY": str(entry)})
    errf = open(err_path, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen([sys.executable, str(boot)], cwd=str(entry.parent),
                            stdout=subprocess.DEVNULL, stderr=errf, env=env,
                            creationflags=0x08000000)
    deadline = time.time() + wait
    try:
        while time.time() < deadline and not probe.exists() and proc.poll() is None:
            time.sleep(0.25)
        if probe.exists():
            time.sleep(0.2)
    finally:
        died = proc.poll() is not None
        if not died:
            proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        errf.close()
    stderr = err_path.read_text(encoding="utf-8", errors="replace") if err_path.exists() else ""
    data = _read_json(probe) if probe.exists() else None
    return data, died, stderr, proc.pid


def _uses_pygame(entry: Path) -> bool:
    return bool(_PYGAME_RX.search(entry.read_text(encoding="utf-8", errors="replace")))


def _screen_ok(path: str):
    """Non-blank = at least 3% of pixels differ from the dominant colour."""
    from PIL import Image  # noqa: WPS433
    im = Image.open(path).convert("RGB")
    im.thumbnail((300, 300))
    colors = im.getcolors(maxcolors=1_000_000) or []
    total = sum(c for c, _ in colors) or 1
    dom = max((c for c, _ in colors), default=total)
    nondom = 1 - dom / total
    return nondom > 0.03, nondom


def _pygame_window(entry: Path, ev: Path, wait: int):
    """pygame has no Tk widgets: launch with pythonw, capture the window, require non-blank."""
    try:
        from pywinauto import Desktop  # noqa: WPS433
    except Exception as e:  # noqa: BLE001
        return Result(False, f"pywinauto unavailable: {e!r}")
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pyw if pyw.exists() else sys.executable)
    err_path = ev / "smoke-stderr.txt"
    errf = open(err_path, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen([exe, str(entry)], cwd=str(entry.parent), stdout=subprocess.DEVNULL,
                            stderr=errf, env=tool_env(), creationflags=0x08000000)
    shot, win, deadline = ev / "smoke.png", None, time.time() + wait
    try:
        while time.time() < deadline and proc.poll() is None:
            try:
                found = Desktop(backend="uia").windows(title_re=".*", visible_only=True,
                                                       process=proc.pid)
                if found:
                    win = found[0]
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(0.5)
        if win is not None:
            time.sleep(1.0)
            win.capture_as_image().save(shot)
            try:
                win.close()
            except Exception:  # noqa: BLE001
                pass
    except Exception as e:  # noqa: BLE001
        errf.write(f"\n[appforge] capture error: {e!r}")
    finally:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        errf.close()
    stderr = err_path.read_text(encoding="utf-8", errors="replace")
    if win is None or not shot.exists():
        return Result(False, "pygame window did not appear" + (" - app crashed" if proc.returncode else ""),
                      tail(stderr, 3000), details={"stdout": "", "texts": [], "screenshot": ""})
    ok, frac = _screen_ok(str(shot))
    det = {"stdout": "", "texts": [], "screenshot": str(shot), "window_via": "pygame-screenshot"}
    if not ok:
        return Result(False, f"pygame window is BLANK (non-background pixels {frac:.1%} < 3%)",
                      tail(stderr, 3000), details=det)
    return Result(True, f"pygame window non-blank ({frac:.1%} non-background pixels)",
                  tail(stderr, 3000), details=det)


def _probe_judge(entry: Path, ev: Path, wait: int) -> Result:
    data, died, stderr, pid = _run_tk_probe(entry, ev, wait)
    det = {"stdout": "", "pid": pid, "window_via": "tk-probe", "app": str(entry)}
    if data is None:
        if died:
            return Result(False, f"app crashed before its window appeared (see traceback)",
                          tail(stderr, 4000), details=det)
        return Result(False, f"no window within {wait}s (app still running, nothing shown)",
                      tail(stderr, 3000), details=det)
    title = data.get("title", "")
    texts = list(data.get("texts") or [])
    content = [t for t in texts if t != title and t not in _CHROME]
    det.update({"texts": texts, "title": title, "widget_error": data.get("error", "")})
    if not content:
        return Result(False, f"window is EMPTY (title '{title}' only, no text widgets)",
                      tail(stderr, 3000), details=det)
    if len(texts) < 2:
        return Result(False, f"window shows only {len(texts)} text(s); needs >=2", tail(stderr, 3000),
                      details=det)
    return Result(True, f"window up with {len(texts)} visible texts (tk-probe)", tail(stderr, 3000),
                  details=det)


def _smoke_at(entry: Path, ev: Path, wait: int = 10) -> Result:
    entry, ev = Path(entry).resolve(), Path(ev).resolve()
    if not entry.exists():
        return Result(False, f"entry missing: {entry}")
    if _uses_pygame(entry):
        return _pygame_window(entry, ev, wait)
    return _probe_judge(entry, ev, wait)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    return _smoke_at(_entry(d), evidence_dir(d))


def smells(d: Path) -> Result:
    bad, has_loop, has_tk = [], False, False
    for f in _py_files(Path(d)):
        txt = f.read_text(encoding="utf-8", errors="replace")
        for i, line in enumerate(txt.splitlines(), 1):
            if _SMELL_RX.search(line):
                bad.append(f"{f.name}:{i}: {line.strip()[:80]}")
        has_loop |= bool(_LOOP_RX.search(txt))
        has_tk |= bool(re.search(r"tk\.Tk\(|Tk\(\)|pygame", txt))
    if bad:
        return Result(False, "placeholder text found - replace it with real content", "\n".join(bad[:20]))
    if not (has_loop and has_tk):
        return Result(False, "no window code (need Tk() + mainloop(), or pygame)",
                      "add a Tk root window and call root.mainloop() in the entry file")
    return Result(True, "no placeholder text; window code present")


def install(d: Path, opts: dict, build_res: Result) -> Result:
    try:
        import win_install  # noqa: WPS433
    except Exception:  # noqa: BLE001
        return Result(False, "win_install module missing")
    d = Path(d)
    r = win_install.install_app(_app_name(d), d, _entry(d).name, KIND)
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
    entry = Path(inst) / _entry(d).name
    if not entry.exists():
        return Result(False, f"installed entry missing: {entry}")
    return _smoke_at(entry, evidence_dir(d))


def rollback(d: Path, opts: dict) -> Result:
    try:
        import win_install  # noqa: WPS433
    except Exception:  # noqa: BLE001
        return Result(False, "win_install module missing")
    return win_install.rollback_app(_app_name(Path(d)))
