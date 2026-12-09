"""appforge Windows install/launch/UI-check helpers. Stdlib + pywinauto (lazy import). Never raises.

Install layout:
  PROGRAMS = %LOCALAPPDATA%/Programs/AppForge/<slug>/        (current copy)
             .../<slug>.bak/                                  (previous copy, rollback)
             .../<slug>.manifest.json / <slug>.bak.manifest.json
  Start Menu: %APPDATA%/Microsoft/Windows/Start Menu/Programs/AppForge/<name>.lnk
  Desktop:    <Desktop>/<name>.lnk
  Uninstall:  HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\AppForge-<slug>
  CLI shim:   ~/.local/bin/<slug>.cmd (marker line: rem appforge-shim)

CLI: python win_install.py uninstall "<name>"  |  python win_install.py texts <pid|exe>
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from ctypes import wintypes
from pathlib import Path

from common import Result, JAVA_HOME, names

CREATE_NO_WINDOW = 0x08000000
SHIM_MARKER = "rem appforge-shim"
UNINST_ROOT = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
PROGRAMS = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Programs" / "AppForge"
START_DIR = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "AppForge"
BIN_DIR = Path.home() / ".local" / "bin"
THIS_FILE = Path(__file__).resolve()


# ---------- small helpers ----------------------------------------------------------------------
def _slug(name: str) -> str:
    return names(name)["__APP_SLUG__"]


def _safe_file(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name.strip()) or "App"


def _desktop_dir() -> Path:
    try:
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders")
        raw, _ = winreg.QueryValueEx(k, "Desktop")
        winreg.CloseKey(k)
        return Path(os.path.expandvars(raw))
    except OSError:
        return Path.home() / "Desktop"


def _pythonw() -> str:
    p = Path(sys.executable).with_name("pythonw.exe")
    return str(p) if p.exists() else sys.executable


def _ps(script: str, env_extra: dict, timeout: int = 60) -> tuple[int, str]:
    env = dict(os.environ)
    env.update({k: str(v) for k, v in env_extra.items()})
    cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
           "-ExecutionPolicy", "Bypass", "-Command", script]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=timeout, env=env, creationflags=CREATE_NO_WINDOW)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:  # noqa: BLE001
        return 1, repr(e)


def _make_lnk(lnk: Path, target: str, args: str, wd: str, icon: str | None) -> str:
    lnk.parent.mkdir(parents=True, exist_ok=True)
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:AF_LNK);"
              "$s.TargetPath=$env:AF_TARGET;$s.Arguments=$env:AF_ARGS;$s.WorkingDirectory=$env:AF_WD;"
              "if($env:AF_ICON){$s.IconLocation=$env:AF_ICON};$s.Save()")
    rc, out = _ps(script, {"AF_LNK": lnk, "AF_TARGET": target, "AF_ARGS": args, "AF_WD": wd,
                           "AF_ICON": icon or ""})
    return "" if rc == 0 and lnk.exists() else f"shortcut failed ({lnk}): {out.strip()[:300]}"


def _resolve_target(dest: Path, exe_rel: str, args: str) -> tuple[str, str]:
    """Return (target exe, full args) for the entry file under dest."""
    main = dest / exe_rel
    ext = main.suffix.lower()
    if ext == ".exe":
        return str(main), args
    if ext in (".py", ".pyw"):
        return _pythonw(), f'"{main}" {args}'.strip()
    if ext == ".html":
        for c in (Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                  Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")):
            if c.exists():
                return str(c), f"--app={main.as_uri()} {args}".strip()
        found = shutil.which("msedge.exe")
        if found:
            return found, f"--app={main.as_uri()} {args}".strip()
        raise RuntimeError("msedge.exe not found for .html app")
    if ext == ".jar":
        return str(Path(JAVA_HOME) / "bin" / "javaw.exe"), f'-jar "{main}" {args}'.strip()
    return str(main), args


def _apply(m: dict) -> list[str]:
    """(Re)write shortcuts + registry for manifest m. Returns error strings."""
    errs = []
    lnk_name = _safe_file(m["name"]) + ".lnk"
    dest = Path(m["install_dir"])
    icon = m.get("icon") or None
    for lnk in (START_DIR / lnk_name, _desktop_dir() / lnk_name):
        e = _make_lnk(lnk, m["target"], m["args"], str(dest), icon)
        if e:
            errs.append(e)
    try:
        key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, f"{UNINST_ROOT}\\AppForge-{m['slug']}",
                                 0, winreg.KEY_WRITE)
        vals = {"DisplayName": m["name"], "InstallLocation": str(dest), "Publisher": "AppForge",
                "DisplayIcon": icon or m["target"],
                "UninstallString": f'"{sys.executable}" "{THIS_FILE}" uninstall "{m["name"]}"'}
        for k, v in vals.items():
            winreg.SetValueEx(key, k, 0, winreg.REG_SZ, str(v))
        winreg.CloseKey(key)
    except OSError as e:
        errs.append(f"registry write failed: {e}")
    return errs


def _manifest_path(slug: str, bak: bool = False) -> Path:
    return PROGRAMS / (f"{slug}.bak.manifest.json" if bak else f"{slug}.manifest.json")


def _read_manifest(slug: str, bak: bool = False) -> dict | None:
    p = _manifest_path(slug, bak)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _remove_shortcuts_and_reg(name: str, slug: str) -> list[str]:
    errs = []
    lnk_name = _safe_file(name) + ".lnk"
    for lnk in (START_DIR / lnk_name, _desktop_dir() / lnk_name):
        try:
            if lnk.exists():
                lnk.unlink()
        except OSError as e:
            errs.append(f"could not remove {lnk}: {e}")
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, f"{UNINST_ROOT}\\AppForge-{slug}")
    except FileNotFoundError:
        pass
    except OSError as e:
        errs.append(f"registry delete failed: {e}")
    try:
        if START_DIR.exists() and not any(START_DIR.iterdir()):
            START_DIR.rmdir()
    except OSError:
        pass
    return errs


# ---------- install / uninstall / rollback --------------------------------------------------------
def install_app(name: str, src_dir, exe_rel: str, kind: str, args: str = "", icon=None) -> Result:
    try:
        src = Path(src_dir)
        slug = _slug(name)
        if not src.is_dir():
            return Result(False, f"install failed: source folder missing: {src}")
        if not (src / exe_rel).exists():
            return Result(False, f"install failed: entry file '{exe_rel}' not found in {src}. "
                                 "Build it first or fix exe_rel.")
        PROGRAMS.mkdir(parents=True, exist_ok=True)
        dest = PROGRAMS / slug
        bak = PROGRAMS / (slug + ".bak")
        if bak.exists():
            shutil.rmtree(bak, ignore_errors=True)
            if bak.exists():
                return Result(False, f"install failed: cannot clear old backup {bak} (files in use?)")
        if _manifest_path(slug, bak=True).exists():
            _manifest_path(slug, bak=True).unlink()
        if dest.exists():
            try:
                dest.rename(bak)
            except OSError as e:
                return Result(False, f"install failed: cannot move old copy aside ({e}). Close the app and retry.")
        if _manifest_path(slug).exists():
            _manifest_path(slug).replace(_manifest_path(slug, bak=True))

        try:
            shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", ".git", ".appforge"))
            target, full_args = _resolve_target(dest, exe_rel, args)
        except Exception as e:  # noqa: BLE001  roll the copy back
            shutil.rmtree(dest, ignore_errors=True)
            if bak.exists():
                bak.rename(dest)
                if _manifest_path(slug, bak=True).exists():
                    _manifest_path(slug, bak=True).replace(_manifest_path(slug))
            return Result(False, f"install failed while copying: {e}")

        m = {"name": name, "slug": slug, "kind": kind, "exe_rel": exe_rel, "args": full_args,
             "target": target, "icon": str(icon) if icon else "", "install_dir": str(dest)}
        _manifest_path(slug).write_text(json.dumps(m, indent=1), encoding="utf-8")
        errs = _apply(m)
        if errs:
            return Result(False, "install incomplete: " + "; ".join(errs), details=m)
        lnk = START_DIR / (_safe_file(name) + ".lnk")
        return Result(True, f"installed '{name}' to {dest}; Start Menu + Desktop shortcuts; "
                            "listed in Apps & features",
                      artifacts=[str(dest), str(lnk)],
                      details={"install_dir": str(dest), "shortcut": str(lnk), "target": target,
                               "args": full_args, "backup": str(bak) if bak.exists() else ""})
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install failed: {e!r}")


def uninstall_app(name: str) -> Result:
    try:
        slug = _slug(name)
        dest = PROGRAMS / slug
        bak = PROGRAMS / (slug + ".bak")
        errs = _remove_shortcuts_and_reg(name, slug)
        for d in (dest, bak):
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
                if d.exists():
                    errs.append(f"could not fully remove {d} (files in use?)")
        for bm in (_manifest_path(slug), _manifest_path(slug, bak=True)):
            try:
                if bm.exists():
                    bm.unlink()
            except OSError as e:
                errs.append(str(e))
        if errs:
            return Result(False, "uninstall incomplete: " + "; ".join(errs))
        return Result(True, f"uninstalled '{name}'")
    except Exception as e:  # noqa: BLE001
        return Result(False, f"uninstall failed: {e!r}")


def rollback_app(name: str) -> Result:
    try:
        slug = _slug(name)
        dest = PROGRAMS / slug
        bak = PROGRAMS / (slug + ".bak")
        if not bak.exists():
            r = uninstall_app(name)
            return Result(r.ok, "no backup; " + r.summary, details=r.details)
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
            if dest.exists():
                return Result(False, f"rollback failed: could not clear {dest} (files in use?)")
        bak.rename(dest)
        bm = _manifest_path(slug, bak=True)
        if bm.exists():
            bm.replace(_manifest_path(slug))
        m = _read_manifest(slug)
        if m:
            errs = _apply(m)
            if errs:
                return Result(False, "rollback restored files but: " + "; ".join(errs))
        return Result(True, f"rolled back '{name}' to previous copy")
    except Exception as e:  # noqa: BLE001
        return Result(False, f"rollback failed: {e!r}")


# ---------- CLI shim ---------------------------------------------------------------------------
def install_cli(name: str, target_path, args_prefix: str = "") -> Result:
    try:
        slug = _slug(name)
        BIN_DIR.mkdir(parents=True, exist_ok=True)
        shim = BIN_DIR / f"{slug}.cmd"
        if shim.exists() and SHIM_MARKER not in shim.read_text(encoding="utf-8", errors="replace"):
            return Result(False, f"refused: {shim} exists and is not an appforge shim; "
                                 "pick another name or delete it yourself")
        body = f'@echo off\r\n{SHIM_MARKER}\r\n"{target_path}" {args_prefix} %*\r\n'
        shim.write_text(body, encoding="utf-8", newline="")
        return Result(True, f"CLI shim written: {shim}", artifacts=[str(shim)],
                      details={"shim": str(shim), "target": str(target_path)})
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install_cli failed: {e!r}")


def uninstall_cli(name: str) -> Result:
    try:
        shim = BIN_DIR / f"{_slug(name)}.cmd"
        if not shim.exists():
            return Result(True, "no CLI shim to remove")
        if SHIM_MARKER not in shim.read_text(encoding="utf-8", errors="replace"):
            return Result(False, f"refused: {shim} is not an appforge shim")
        shim.unlink()
        return Result(True, f"removed {shim}")
    except Exception as e:  # noqa: BLE001
        return Result(False, f"uninstall_cli failed: {e!r}")


# ---------- launch + UI inspection -------------------------------------------------------------
def _split_args(s: str) -> list[str]:
    if not s:
        return []
    return [t[1:-1] if len(t) >= 2 and t[0] == t[-1] == '"' else t
            for t in shlex.split(s, posix=False)]


def launch(target, args: str = "", cwd=None) -> int:
    t = str(target)
    cmd = [_pythonw(), t] if t.lower().endswith((".py", ".pyw")) else [t]
    cmd += _split_args(args)
    p = subprocess.Popen(cmd, cwd=str(cwd) if cwd else str(Path(t).parent),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
    _PROCS[p.pid] = p
    return p.pid


_PROCS: dict = {}  # pid -> Popen we launched (reaped on close)


def close_pid(pid: int) -> bool:
    ok = False
    try:
        p = subprocess.run(["taskkill", "/PID", str(int(pid)), "/T", "/F"], capture_output=True,
                           text=True, timeout=30, creationflags=CREATE_NO_WINDOW)
        ok = p.returncode == 0
    except Exception:  # noqa: BLE001
        pass
    proc = _PROCS.pop(int(pid), None)
    if proc is not None:
        try:
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            pass
    return ok


def _image_name(pid: int) -> str:
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                                   wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(1024)
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                return Path(buf.value).name.lower()
        finally:
            k32.CloseHandle(h)
    except Exception:  # noqa: BLE001
        pass
    return ""


def _find_window(key, title_re: str | None, wait: float):
    from pywinauto import Desktop  # lazy: keeps module importable without pywinauto
    deadline = time.time() + max(wait, 0)
    while True:
        try:
            wins = Desktop(backend="uia").windows()
        except Exception:  # noqa: BLE001
            wins = []
        for w in wins:
            try:
                pid = w.process_id()
                title = w.window_text() or ""
            except Exception:  # noqa: BLE001
                continue
            ok = False
            if isinstance(key, int):
                ok = pid == key
            elif key:
                ok = _image_name(pid) == Path(str(key)).name.lower()
            if not ok and title_re:
                ok = re.search(title_re, title) is not None
            if ok:
                return w
        if time.time() >= deadline:
            return None
        time.sleep(0.5)


def _collect_texts(w) -> list[str]:
    out, seen = [], set()

    def add(s):
        s = (s or "").strip()
        if s and s not in seen and len(out) < 400:
            seen.add(s)
            out.append(s)

    try:
        add(w.window_text())
    except Exception:  # noqa: BLE001
        pass
    try:
        descendants = w.descendants()
    except Exception:  # noqa: BLE001
        descendants = []
    for d in descendants:
        for getter in (lambda: d.window_text(), lambda: d.element_info.name):
            try:
                add(getter())
            except Exception:  # noqa: BLE001
                pass
    return out


def gui_texts(pid_or_exe, title_re: str | None = None, wait: float = 8) -> list[str]:
    """Visible texts of the top-level window of pid or process image name (e.g. 'myapp.exe')."""
    try:
        key = int(pid_or_exe) if str(pid_or_exe).isdigit() else pid_or_exe
        w = _find_window(key, title_re, wait)
        return _collect_texts(w) if w is not None else []
    except Exception:  # noqa: BLE001
        return []


def smoke_gui(target, args: str = "", title_re: str | None = None, wait: float = 10,
              shot_dir=None) -> Result:
    try:
        pid = launch(target, args)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"GUI smoke FAIL: could not launch {target}: {e!r}")
    window_title, texts, shot, err = "", [], "", ""
    try:
        from pywinauto import Desktop  # noqa: F401  (import check)
        w = _find_window(pid, title_re, wait)
        if w is None:
            err = f"no window appeared within {wait}s for pid {pid}"
        else:
            window_title = w.window_text() or ""
            texts = _collect_texts(w)
            if not texts:
                err = "window found but exposes no text (empty UI?)"
            try:
                from PIL import ImageGrab
                r = w.rectangle()
                d = Path(shot_dir or tempfile.gettempdir())
                d.mkdir(parents=True, exist_ok=True)
                shot_path = d / f"appforge-smoke-{pid}-{int(time.time())}.png"
                ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True).save(shot_path)
                shot = str(shot_path)
            except Exception as e:  # noqa: BLE001
                err = err or f"screenshot failed: {e!r}"
    except Exception as e:  # noqa: BLE001
        err = f"UI inspection error: {e!r}"
    finally:
        close_pid(pid)
    details = {"texts": texts, "screenshot": shot, "pid": pid, "window_title": window_title}
    if err and (not texts or window_title == ""):
        return Result(False, f"GUI smoke FAIL: {err}", details=details)
    if not texts:
        return Result(False, f"GUI smoke FAIL: {err or 'no texts'}", details=details)
    summary = f"GUI smoke ok: window '{window_title}', {len(texts)} texts"
    if err:
        summary += f" (note: {err})"
    return Result(True, summary, artifacts=[shot] if shot else [], details=details)


# ---------- CLI ------------------------------------------------------------------------------
if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("usage: win_install.py uninstall <name> | texts <pid|exe>")
        sys.exit(2)
    cmd, arg = sys.argv[1], sys.argv[2]
    if cmd == "uninstall":
        r = uninstall_app(arg)
        print(r.summary)
        sys.exit(0 if r.ok else 1)
    if cmd == "texts":
        texts = gui_texts(arg)
        print("\n".join(texts))
        sys.exit(0 if texts else 1)
    print(f"unknown command: {cmd}")
    sys.exit(2)
