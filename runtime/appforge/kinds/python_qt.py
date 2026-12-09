"""kind python-qt: Windows desktop app in PySide6 (Qt 6). Generic Qt probe works for any Qt app.

Probe: runs the real entry with a bootstrap that hooks QApplication.exec, waits ~1.5 s, then walks
every visible top-level window and collects titles, labels, buttons, line edits, list/table/tree items,
tab texts, combo/group/status texts and menu/toolbar action texts. Also grabs a screenshot. The app is
then killed. UIA text (win_install.gui_texts) is a backup when Qt texts are too few.
"""
from __future__ import annotations

import importlib
import json
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,
                    count_tests_in_output, tail)

KIND = "python-qt"
DESCRIPTION = "Windows desktop app in Python PySide6 (Qt 6): menus, lists, tabs; Qt GUI probe, Start Menu install"
LANGUAGES = ["python"]
GUIDE = """python-qt playbook (PySide6, Windows):
LAYOUT: app.pyw = entry (calls run_app()). Package <ident>/: model.py (rules, no Qt, JSON in AppData),
  main_window.py (QMainWindow + menus + toolbar + status bar + QTabWidget pages).
  One QWidget subclass per tab/screen; layouts (QVBoxLayout/QHBoxLayout/QGridLayout) only, no fixed positions.
  Every button/label/menu has real text. Use QListWidget for lists, QTableWidget for tables.
LOGIC: keep rules in model.py with unittest tests in tests/ (>=3 tests, real asserts, temp dirs).
WIDGET TESTS: tests/test_main_window.py sets QT_QPA_PLATFORM=offscreen, builds MainWindow, clicks
  buttons with .click(), asserts .text() / list items. This is how you prove the UI works.
DEMANDS: each demand = visible text, e.g. "- [ ] Adds an item | ui: \\"Add\\"". The probe reads window
  title, labels, button texts, list items, tab texts and menu texts. Need >=2 texts or the window is EMPTY.
NEVER: block the UI thread (no sleep loops); no print-only apps; no 'Hello World', no TODO/Lorem;
  no QMainWindow with no central widget; no QMessageBox on startup (it blocks the probe).
PITFALLS: QLineEdit.text() is str (strip it). Catch OSError on save. Use setCurrentRow for list selection.
  A Python error inside a slot prints a Traceback: probe FAILs on it. Entry must call app.exec().
FINISH: python -m unittest discover -s tests -t . -v  ->  appforge verify <dir> until PASS  ->  appforge install <dir>."""

_SKIP = {".appforge", "__pycache__", "tests", "build", "dist", ".git", ".venv", "venv"}
_QT_RX = re.compile(r"(?:^|\n)\s*(?:from|import)\s+(PySide6|PyQt6|PyQt5)\b")
_SMELL_RX = re.compile(r"Hello World|\bTODO\b|Lorem", re.IGNORECASE)
_EXEC_RX = re.compile(r"\.exec\(|\.exec_\(")
_CHROME = {"System", "Minimize", "Maximize", "Restore", "Close", "Help", ""}

# Bootstrap run with python.exe. Hooks QApplication.exec/exec_ so a probe timer is armed right before
# the event loop starts, dumps visible widget texts + screenshot to APPFORGE_PROBE, then keeps running.
BOOT = r'''
import importlib, json, os, runpy, sys, traceback

PROBE = os.environ.get("APPFORGE_PROBE")
SHOT = os.environ.get("APPFORGE_SHOT")
ENTRY = os.environ.get("APPFORGE_ENTRY")
QT = os.environ.get("APPFORGE_QT", "PySide6")
DELAY_MS = int(os.environ.get("APPFORGE_DELAY_MS", "1500"))
qtcore = importlib.import_module(QT + ".QtCore")
qtw = importlib.import_module(QT + ".QtWidgets")
_keep = []
_state = {"armed": False}
CHROME = {"System", "Minimize", "Maximize", "Restore", "Close", "Help", ""}


def _add(out, s, limit=300):
    s = str(s or "").replace("&", "").strip()[:limit]
    if s:
        out.append(s)


def _tree(item, out):
    for c in range(item.columnCount()):
        _add(out, item.text(c))
    for i in range(item.childCount()):
        _tree(item.child(i), out)


def _collect(top):
    out = []
    _add(out, top.windowTitle())
    for w in [top] + list(top.findChildren(qtw.QWidget)):
        if w is not top and not w.isVisible():
            continue
        if isinstance(w, qtw.QLabel):
            _add(out, w.text(), 1000)
        elif isinstance(w, qtw.QAbstractButton):
            _add(out, w.text())
        elif isinstance(w, qtw.QLineEdit):
            _add(out, w.text())
        elif isinstance(w, qtw.QComboBox):
            _add(out, w.currentText())
        elif isinstance(w, qtw.QGroupBox):
            _add(out, w.title())
        elif isinstance(w, (qtw.QTextEdit, qtw.QPlainTextEdit)):
            _add(out, w.toPlainText(), 2000)
        elif isinstance(w, qtw.QTabBar):
            for i in range(w.count()):
                _add(out, w.tabText(i))
        elif isinstance(w, qtw.QListWidget):
            for i in range(w.count()):
                _add(out, w.item(i).text())
        elif isinstance(w, qtw.QTableWidget):
            for c in range(w.columnCount()):
                h = w.horizontalHeaderItem(c)
                if h is not None:
                    _add(out, h.text())
            for r in range(w.rowCount()):
                for c in range(w.columnCount()):
                    it = w.item(r, c)
                    if it is not None:
                        _add(out, it.text())
        elif isinstance(w, qtw.QTreeWidget):
            for c in range(w.columnCount()):
                _add(out, w.headerItem().text(c))
            for i in range(w.topLevelItemCount()):
                _tree(w.topLevelItem(i), out)
    if isinstance(top, qtw.QMainWindow):
        _add(out, top.statusBar().currentMessage())
        for a in top.menuBar().actions():
            _add(out, a.text())
            m = a.menu()
            if m is not None:
                for sub in m.actions():
                    _add(out, sub.text())
        for tb in top.findChildren(qtw.QToolBar):
            for a in tb.actions():
                _add(out, a.text())
    return out


def _dump():
    data = {"texts": [], "title": "", "error": "", "windows": 0, "screenshot": ""}
    try:
        wins = [w for w in qtw.QApplication.topLevelWidgets()
                if w.isWindow() and w.isVisible() and not isinstance(w, qtw.QMenu)]
        data["windows"] = len(wins)
        seen = []
        for w in wins:
            for t in _collect(w):
                if t not in seen:
                    seen.append(t)
        data["texts"] = seen
        if wins:
            data["title"] = str(wins[0].windowTitle()).replace("&", "").strip()
            try:
                wins[0].grab().save(SHOT)
                data["screenshot"] = SHOT
            except Exception:
                data["error"] = "screenshot failed: " + traceback.format_exc()
    except Exception:
        data["error"] = "probe failed: " + traceback.format_exc()
    tmp = PROBE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, PROBE)


def _arm():
    if _state["armed"]:
        return
    _state["armed"] = True
    t = qtcore.QTimer()
    t.setSingleShot(True)
    t.timeout.connect(_dump)
    t.start(DELAY_MS)
    _keep.append(t)


def _patch(name):
    cls = qtw.QApplication
    orig = getattr(cls, name, None)
    if orig is None:
        return
    is_static = isinstance(cls.__dict__.get(name), staticmethod)

    def wrapper(*a, **k):
        if PROBE:
            _arm()
        return orig(*a, **k)

    setattr(cls, name, staticmethod(wrapper) if is_static else wrapper)


if PROBE:
    _patch("exec")
    _patch("exec_")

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


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _meta(d: Path) -> dict:
    try:
        return json.loads((Path(d) / ".appforge.json").read_text(encoding="utf-8"))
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
        if p.exists() and _EXEC_RX.search(_read(p)):
            return p
    return d / "app.pyw"


def _qt_module(d: Path) -> str:
    """Which Qt binding the project imports (the probe must hook the same one)."""
    for f in _py_files(Path(d)):
        m = _QT_RX.search(_read(f))
        if m:
            return m.group(1)
    return "PySide6"


def _package(d: Path) -> str | None:
    for p in sorted(Path(d).iterdir()):
        if p.is_dir() and p.name not in _SKIP and (p / "__init__.py").exists():
            return p.name
    return None


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def detect(d: Path) -> int:
    for f in _py_files(Path(d)):
        if _QT_RX.search(_read(f)):
            return 75
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        mapping = names(name)
        written = substitute_tree(TEMPLATES / KIND, Path(d), mapping)
        for f in Path(d).rglob("*.pyw"):  # substitute_tree skips .pyw content
            txt = _read(f)
            for k, v in mapping.items():
                txt = txt.replace(k, v)
            f.write_text(txt, encoding="utf-8", newline="")
        return Result(True, f"scaffolded {len(written)} files (python-qt)",
                      artifacts=[str(Path(d) / "app.pyw")])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(traceback.format_exc()))


def _qt_env(extra: dict | None = None) -> dict:
    env = {"QT_QPA_PLATFORM": "offscreen"}
    env.update(extra or {})
    return tool_env(env)


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    entry = _entry(d)
    if not entry.exists():
        return Result(False, f"{entry.name} missing - run appforge new python-qt")
    rc, out = run([sys.executable, "-m", "compileall", "-q", "."], cwd=d)
    if rc != 0:
        return Result(False, "compileall failed (syntax error)", tail(out))
    rc2, out2 = run([sys.executable, "-m", "py_compile", entry.name], cwd=entry.parent)
    if rc2 != 0:
        return Result(False, f"{entry.name} does not compile", tail(out2))
    pkg = _package(d)
    if pkg:
        rc3, out3 = run([sys.executable, "-c", f"import {pkg}.main_window, {pkg}.model"], cwd=d,
                        env=_qt_env())
        if rc3 != 0:
            return Result(False, f"import of {pkg} failed (is PySide6 installed? python -m pip install PySide6)",
                          tail(out3))
        out2 += out3
    return Result(True, f"compiled python sources incl. {entry.name}", tail(out + out2),
                  artifacts=[str(entry)])


def test(d: Path, opts: dict) -> Result:
    rc, out = run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"],
                  cwd=Path(d), env=_qt_env())
    n = count_tests_in_output(out)
    if rc != 0:
        return Result(False, f"unit tests failed (rc {rc})", tail(out), details={"tests": n})
    if n == 0:
        return Result(False, "0 tests ran - add tests in tests/", tail(out), details={"tests": 0})
    return Result(True, f"{n} unit tests passed (offscreen Qt)", tail(out), details={"tests": n})


def _run_probe(entry: Path, ev: Path, wait: int, qt: str) -> dict:
    boot = ev / "qtprobe.py"
    boot.write_text(BOOT, encoding="utf-8")
    probe = ev / "qt-widgets.json"
    shot = ev / "qt-smoke.png"
    for p in (probe, shot):
        p.unlink(missing_ok=True)
    err_path = ev / "qt-smoke-stderr.txt"
    env = tool_env({"APPFORGE_PROBE": str(probe), "APPFORGE_SHOT": str(shot),
                    "APPFORGE_ENTRY": str(entry), "APPFORGE_QT": qt})
    errf = open(err_path, "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen([sys.executable, str(boot)], cwd=str(entry.parent),
                            stdout=subprocess.DEVNULL, stderr=errf, env=env, creationflags=0x08000000)
    res = {"data": None, "died": False, "extra": [], "pid": proc.pid, "shot": shot}
    try:
        deadline = time.time() + wait
        while time.time() < deadline and not probe.exists() and proc.poll() is None:
            time.sleep(0.25)
        if probe.exists():
            time.sleep(0.2)
            res["data"] = _read_json(probe)
            if res["data"] is not None and len(res["data"].get("texts") or []) < 2 and proc.poll() is None:
                try:  # backup: UI Automation texts of the live window
                    import win_install  # noqa: WPS433
                    res["extra"] = win_install.gui_texts(proc.pid, wait=2) or []
                except Exception:  # noqa: BLE001
                    res["extra"] = []
    finally:
        res["died"] = proc.poll() is not None
        if not res["died"]:
            proc.kill()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        errf.close()
    res["stderr"] = _read(err_path) if err_path.exists() else ""
    return res


def _blank_check(shot: Path):
    try:
        from PIL import Image  # noqa: WPS433
    except Exception:  # noqa: BLE001
        return True, None
    im = Image.open(shot).convert("RGB")
    im.thumbnail((300, 300))
    colors = im.getcolors(maxcolors=1_000_000) or []
    total = sum(c for c, _ in colors) or 1
    dom = max((c for c, _ in colors), default=total)
    frac = 1 - dom / total
    return frac > 0.03, frac


def _judge(entry: Path, ev: Path, wait: int, qt: str) -> Result:
    r = _run_probe(entry, ev, wait, qt)
    data, stderr = r["data"], r["stderr"]
    det = {"stdout": "", "pid": r["pid"], "window_via": "qt-probe", "app": str(entry), "qt": qt,
           "uia_texts": r["extra"]}
    if data is None:
        if r["died"]:
            return Result(False, "app crashed before its window appeared (see traceback)",
                          tail(stderr, 4000), details=det)
        return Result(False, f"no window within {wait}s (app still running, nothing shown)",
                      tail(stderr, 3000), details=det)
    texts = list(data.get("texts") or [])
    texts += [t for t in r["extra"] if t not in texts]
    title = str(data.get("title") or "")
    det.update({"texts": texts, "title": title, "windows": data.get("windows", 0),
                "screenshot": str(r["shot"]) if r["shot"].exists() else "",
                "probe_error": data.get("error", "")})
    if "Traceback" in stderr:
        return Result(False, "app raised a Python error while running (see traceback)",
                      tail(stderr, 4000), details=det)
    if data.get("error"):
        return Result(False, "probe could not read the window (see details)",
                      tail(data["error"], 3000), details=det)
    if not data.get("windows"):
        return Result(False, "app is running but no window is visible", tail(stderr, 3000), details=det)
    content = [t for t in texts if t != title and t not in _CHROME]
    if not content:
        return Result(False, f"window is EMPTY (title '{title}' only, no text widgets)",
                      tail(stderr, 3000), details=det)
    if len(texts) < 2:
        return Result(False, f"window shows only {len(texts)} text(s); needs >=2", tail(stderr, 3000),
                      details=det)
    if r["shot"].exists():
        ok, frac = _blank_check(r["shot"])
        if not ok:
            return Result(False, f"window screenshot is BLANK ({frac:.1%} non-background pixels)",
                          tail(stderr, 3000), details=det)
    return Result(True, f"window up with {len(texts)} visible texts (qt-probe)", tail(stderr, 3000),
                  details=det)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    entry = _entry(d)
    if not entry.exists():
        return Result(False, f"entry missing: {entry}")
    return _judge(entry.resolve(), evidence_dir(d), 12, _qt_module(d))


def smells(d: Path) -> Result:
    bad, has_qt, has_exec = [], False, False
    for f in _py_files(Path(d)):
        txt = _read(f)
        for i, line in enumerate(txt.splitlines(), 1):
            if _SMELL_RX.search(line):
                bad.append(f"{f.name}:{i}: {line.strip()[:80]}")
        has_qt |= bool(_QT_RX.search(txt))
        has_exec |= bool(_EXEC_RX.search(txt))
    if bad:
        return Result(False, "placeholder text found - replace it with real content", "\n".join(bad[:20]))
    if not (has_qt and has_exec):
        return Result(False, "no Qt window code (need PySide6 QApplication + app.exec())",
                      "create QApplication, a QMainWindow, show() it, then return app.exec()")
    return Result(True, "no placeholder text; Qt window code present")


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
    return _judge(entry.resolve(), evidence_dir(d), 12, _qt_module(d))


def rollback(d: Path, opts: dict) -> Result:
    try:
        import win_install  # noqa: WPS433
    except Exception:  # noqa: BLE001
        return Result(False, "win_install module missing")
    return win_install.rollback_app(_app_name(Path(d)))
