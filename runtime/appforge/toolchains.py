"""appforge toolchains: find (and if allowed, install) every tool a project kind needs.

API used by appforge.py:
  ensure(kind) -> Result   check tools for kind; install missing ones (AF_AUTOINSTALL != "0")
  doctor(fix)  -> Result   table of ALL tools: status | version/path | fix command
CLI: python toolchains.py doctor [--fix] | ensure <kind>
Python 3.10+ stdlib only. Never raises: every public function returns Result.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import common
from common import Result, run, which, ANDROID_HOME, GRADLE_USER_HOME, JAVA_HOME, adb_path, STATE

CACHE_FILE = STATE / "toolchains-cache.json"
CACHE_TTL = 6 * 3600          # seconds a positive probe stays trusted
INSTALL_TIMEOUT = 900
PROBE_TIMEOUT = 60
CARGO_BIN = r"F:\backup\rust\cargo\bin"
EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
_now = time.time              # tests replace this to mock time


# ---- install helpers ---------------------------------------------------------------------
def _winget(pkg_id: str) -> list:
    return ["winget", "install", "-e", "--silent", "--accept-package-agreements",
            "--accept-source-agreements", pkg_id]


def _scoop(app: str) -> list:
    return ["scoop", "install", app]


def _pip(pkg: str) -> list:
    return [sys.executable, "-m", "pip", "install", pkg]


JAVA_EXE = str(Path(JAVA_HOME) / "bin" / "java.exe")
JAVAC_EXE = str(Path(JAVA_HOME) / "bin" / "javac.exe")
SDKMANAGER = str(Path(ANDROID_HOME) / "cmdline-tools" / "latest" / "bin" / "sdkmanager.bat")


# ---- custom probes (return (ok, text)) ------------------------------------------------
def _android_sdk_probe():
    root = Path(ANDROID_HOME)
    plat_dir = root / "platforms"
    plats = sorted(p.name for p in plat_dir.glob("android-*")) if plat_dir.is_dir() else []
    if not any(p in plats for p in ("android-34", "android-36")):
        return False, f"no platforms/android-34 or android-36 under {root}"
    if not (root / "build-tools" / "36.0.0").is_dir():
        return False, f"missing build-tools/36.0.0 under {root}"
    return True, f"{root} platforms {','.join(plats)}; build-tools 36.0.0"


def _gradle_cache_probe():
    d = Path(GRADLE_USER_HOME) / "wrapper" / "dists"
    if not d.is_dir() or not any(d.iterdir()):
        return False, f"empty or missing {d} (first gradle build downloads it)"
    return True, f"{sum(1 for _ in d.iterdir())} gradle dist(s) in {d}"


def _path_probe_factory(path: str):
    def _probe():
        return (True, path) if Path(path).exists() else (False, f"not found: {path}")
    return _probe


# ---- registry ----------------------------------------------------------------------------
# check: argv printing a version; pattern: regex the output must match; func: custom probe;
# install: ordered list of argv (or (argv, stdin_text)) tried until the probe passes.
TOOLS = {
    "python": {"check": [sys.executable, "--version"], "pattern": r"Python 3\.1[0-9]",
               "install": [_winget("Python.Python.3.13"), _scoop("python")]},
    "pip": {"check": [sys.executable, "-m", "pip", "--version"], "pattern": r"^pip ",
            "install": [[sys.executable, "-m", "ensurepip", "--upgrade"]]},
    "node": {"check": ["node", "--version"], "pattern": r"^v\d+",
             "install": [_winget("OpenJS.NodeJS.LTS"), _scoop("nodejs-lts")]},
    "npm": {"check": ["npm", "--version"], "pattern": r"^\d+\.",
            "install": [_winget("OpenJS.NodeJS.LTS"), _scoop("nodejs-lts")]},
    "java": {"check": [JAVA_EXE, "-version"], "pattern": r'version "(17|2\d)',
             "install": [_scoop("temurin17-jdk"), _winget("EclipseAdoptium.Temurin.17.JDK")]},
    "javac": {"check": [JAVAC_EXE, "-version"], "pattern": r"^javac (17|2\d)",
              "install": [_scoop("temurin17-jdk"), _winget("EclipseAdoptium.Temurin.17.JDK")]},
    "android-sdk": {"func": _android_sdk_probe, "install": [
        _scoop("android-clt"),
        ([SDKMANAGER, f"--sdk_root={ANDROID_HOME}", "platforms;android-36",
          "build-tools;36.0.0"], "y\n" * 40),
    ]},
    "adb": {"check": [adb_path(), "version"], "pattern": r"Android Debug Bridge",
            "install": [_scoop("adb"), _winget("Google.PlatformTools")]},
    "gradle-cache": {"func": _gradle_cache_probe, "install": []},   # no safe auto-fix; gradle wrapper fills it
    "cargo": {"check": [str(Path(CARGO_BIN) / "cargo.exe"), "--version"], "pattern": r"^cargo \d",
              "install": [[str(Path(CARGO_BIN) / "rustup.exe"), "toolchain", "install",
                           "stable-x86_64-pc-windows-gnu", "--profile", "default"],
                          [str(Path(CARGO_BIN) / "rustup.exe"), "default",
                           "stable-x86_64-pc-windows-gnu"]]},
    "rustc": {"check": [str(Path(CARGO_BIN) / "rustc.exe"), "-vV"], "pattern": r"host: \S*gnu",
              "install": [[str(Path(CARGO_BIN) / "rustup.exe"), "default",
                           "stable-x86_64-pc-windows-gnu"]]},
    "go": {"check": ["go", "version"], "pattern": r"go version go",
           "install": [_scoop("go"), _winget("GoLang.Go")]},
    "g++": {"check": ["g++", "--version"], "pattern": r"g\+\+",
            "install": [_scoop("winlibs"), _winget("BrechtSanders.WinLibs.POSIX.UCRT")]},
    "cmake": {"check": ["cmake", "--version"], "pattern": r"cmake version",
              "install": [_scoop("cmake"), _winget("Kitware.CMake")]},
    "dotnet": {"check": ["dotnet", "--list-sdks"], "pattern": r"^(8|9|10|11)\.\d",
               "install": [_winget("Microsoft.DotNet.SDK.10"), _winget("Microsoft.DotNet.SDK.8")]},
    "msedge": {"func": _path_probe_factory(EDGE_EXE), "install": [_winget("Microsoft.Edge")]},
    "pywinauto": {"check": [sys.executable, "-c",
                            "import pywinauto;print('pywinauto '+pywinauto.__version__)"],
                  "pattern": r"pywinauto", "install": [_pip("pywinauto")]},
    "PIL": {"check": [sys.executable, "-c", "import PIL;print('PIL '+PIL.__version__)"],
            "pattern": r"PIL", "install": [_pip("pillow")]},
}


def tools_for_kind(kind: str) -> list:
    """kind -> required tool names (kind prefix rules from the contract)."""
    k = (kind or "").lower()
    if k.startswith("android"):
        return ["java", "javac", "android-sdk", "adb", "gradle-cache"]
    if k.startswith("python"):
        return ["python", "pip"] + (["pywinauto"] if "gui" in k else [])
    if k.startswith("web-app"):
        return ["node", "npm", "msedge"]
    if k.startswith("node") or k.startswith("web"):
        return ["node", "npm"]
    if k.startswith("rust"):
        return ["cargo"]
    if k.startswith("go"):
        return ["go"]
    if k.startswith("cpp"):
        return ["g++", "cmake"]
    if k.startswith("dotnet"):
        return ["dotnet"]
    if k.startswith("java"):
        return ["java", "javac"]
    return []


# ---- probing ------------------------------------------------------------------------------
def _first_line(text: str, n: int = 120) -> str:
    for ln in (text or "").splitlines():
        if ln.strip():
            return ln.strip()[:n]
    return ""


def _probe(name: str) -> tuple:
    """(ok, version-or-reason) for one registry tool. Never raises."""
    spec = TOOLS[name]
    try:
        if spec.get("func"):
            return spec["func"]()
        exe = spec["check"][0]
        resolved = exe if Path(exe).is_absolute() else which(exe)
        if not resolved:
            return False, f"'{exe}' not found on PATH"
        rc, out = run([resolved, *spec["check"][1:]], timeout=PROBE_TIMEOUT)
        pat = spec.get("pattern")
        if rc != 0 or (pat and not re.search(pat, out or "", re.M)):
            why = _first_line(out) or "no output"
            return False, f"rc {rc}: {why}"
        return True, _first_line(out)
    except Exception as e:  # noqa: BLE001
        return False, f"probe error: {e!r}"


def _run_install(cmd) -> tuple:
    stdin = None
    if isinstance(cmd, tuple):
        cmd, stdin = cmd
    exe = cmd[0]
    resolved = exe if Path(exe).is_absolute() else (which(exe) or exe)
    rc, out = run([resolved, *cmd[1:]], timeout=INSTALL_TIMEOUT, input=stdin)
    return rc, out


def _fmt_cmd(inst) -> str:
    cmd = inst[0] if isinstance(inst, tuple) else inst
    return " ".join(str(c) for c in cmd)


def _install_and_recheck(name: str) -> tuple:
    """Try each install command in order, re-probing after each. Returns (ok, text, log)."""
    log_lines = []
    for inst in TOOLS[name].get("install", []):
        rc, out = _run_install(inst)
        log_lines.append(f"$ {_fmt_cmd(inst)}  -> rc {rc}  {_first_line(out, 200)}")
        ok, text = _probe(name)
        if ok:
            return True, text, "\n".join(log_lines)
    ok, text = _probe(name)
    return ok, text, "\n".join(log_lines)


def _fix_text(name: str) -> str:
    inst = TOOLS[name].get("install") or []
    if not inst:
        return "no auto-fix (run a gradle build once with network to fill the cache)"
    return _fmt_cmd(inst[0])


def _autoinstall() -> bool:
    return os.environ.get("AF_AUTOINSTALL", "1") != "0"


# ---- cache ---------------------------------------------------------------------------------
def _cache_load() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _cache_get(name: str):
    """Cached version text if a positive result is younger than CACHE_TTL, else None."""
    e = _cache_load().get(name)
    if isinstance(e, dict) and _now() - float(e.get("time", 0)) < CACHE_TTL:
        return e.get("version", "")
    return None


def _cache_put(name: str, version: str) -> None:
    try:
        data = _cache_load()
        data[name] = {"time": _now(), "version": version}
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(data, indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass  # cache is an optimisation only


# ---- public API ---------------------------------------------------------------------------
def ensure(kind: str) -> Result:
    try:
        tools = tools_for_kind(kind)
        if not tools:
            return Result(True, f"no toolchain rules for kind '{kind}' (nothing to check)")
        ok_lines, log_lines, missing = [], [], []
        for t in tools:
            cached = _cache_get(t)
            if cached is not None:
                ok_lines.append(f"{t} (cached)")
                continue
            ok, text = _probe(t)
            if not ok and _autoinstall() and TOOLS[t].get("install"):
                ok, text, ilog = _install_and_recheck(t)
                log_lines.append(ilog)
            if ok:
                _cache_put(t, text)
                ok_lines.append(f"{t}: {text}")
            else:
                missing.append(t)
                log_lines.append(f"MISSING {t}: {text}")
                log_lines.append(f"  fix: {_fix_text(t)}")
        if missing:
            msg = (f"FAIL missing toolchain for {kind}: {', '.join(missing)}. "
                   + " | ".join(f"install {m} with: {_fix_text(m)}" for m in missing))
            return Result(False, msg, "\n".join(log_lines), [], {"missing": missing})
        return Result(True, f"toolchains ready for {kind}: " + "; ".join(ok_lines),
                      "\n".join(log_lines), [], {"tools": tools})
    except Exception as e:  # noqa: BLE001
        return Result(False, f"toolchain check crashed: {e!r}")


def doctor(fix: bool = False) -> Result:
    try:
        rows, n_ok = [], 0
        for name in TOOLS:
            ok, text = _probe(name)
            if not ok and fix and _autoinstall() and TOOLS[name].get("install"):
                ok, text, _ = _install_and_recheck(name)
            if ok:
                n_ok += 1
                _cache_put(name, text)
            rows.append((name, "OK" if ok else "MISSING", text, "-" if ok else _fix_text(name)))
        w = max(len(r[0]) for r in rows)
        table = [f"{'tool':<{w}} | status  | version/path | fix command",
                 "-" * 110]
        for name, status, text, fixcmd in rows:
            table.append(f"{name:<{w}} | {status:<7} | {text[:70]:<70} | {fixcmd}")
        total = len(rows)
        return Result(n_ok == total, f"{n_ok}/{total} tools present", "\n".join(table), [],
                      {"present": n_ok, "total": total})
    except Exception as e:  # noqa: BLE001
        return Result(False, f"doctor crashed: {e!r}")


def _main(argv: list) -> int:
    if not argv or argv[0] not in ("doctor", "ensure"):
        print("usage: python toolchains.py doctor [--fix] | ensure <kind>")
        return 2
    if argv[0] == "doctor":
        r = doctor(fix="--fix" in argv)
        print(r.log)
        print(r.summary)
        return 0 if r.ok else 1
    if len(argv) < 2:
        print("usage: python toolchains.py ensure <kind>")
        return 2
    r = ensure(argv[1])
    print(r.log)
    print(f"PASS {argv[1]}: {r.summary}" if r.ok else r.summary)
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
