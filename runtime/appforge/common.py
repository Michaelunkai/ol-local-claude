"""appforge common helpers. Shared by every kind module. Python 3.10+ stdlib only.

Contract (see CONTRACT.md): every kind module in kinds/ uses Result, run(), tool_env(),
substitute_tree(), names() from here. Never print secrets. Windows-first, forward slashes OK.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"
STATE = ROOT / "state"
STAMP_DIR = ".appforge"          # per-project folder: verified.json, evidence, logs
SKIP_DIRS = {".git", ".gradle", "build", "target", "node_modules", "bin", "obj", "dist",
             "__pycache__", ".venv", "venv", ".appforge", ".idea", ".vs", "out", ".pytest_cache",
             "cmake-build", "_build"}

# ---- toolchain locations on this PC (override with env) --------------------------------
JAVA_HOME = os.environ.get("AF_JAVA_HOME") or os.environ.get("JAVA_HOME") or \
    r"F:\backup\windowsapps\installed\scoop\apps\temurin17-jdk\current"
ANDROID_HOME = os.environ.get("AF_ANDROID_HOME") or os.environ.get("ANDROID_HOME") or \
    r"F:\backup\windowsapps\installed\scoop\apps\android-clt\current"
GRADLE_USER_HOME = os.environ.get("AF_GRADLE_USER_HOME") or os.environ.get("GRADLE_USER_HOME") or \
    r"F:\backup\java\gradle-home"
EXTRA_PATH = [
    rf"{JAVA_HOME}\bin",
    rf"{ANDROID_HOME}\platform-tools",
    r"F:\backup\windowsapps\installed\adb",
    r"F:\backup\windowsapps\installed\scoop\apps\go\current\bin",
    r"F:\backup\rust\cargo\bin",
    r"F:\backup\windowsapps\installed\winlibs\mingw64\bin",
    r"F:\DevKit\sdk\dotnet10",          # intact .NET 10 SDK (C:\Program Files\dotnet SDKs lack Sdks/ = broken)
    r"C:\Program Files\dotnet",
    r"C:\Program Files\nodejs",
    str(Path.home() / ".local" / "bin"),
]


@dataclass
class Result:
    ok: bool
    summary: str = ""
    log: str = ""                       # tail of tool output (keep <= ~6000 chars)
    artifacts: list = field(default_factory=list)   # str paths (apk, exe, dist dir ...)
    details: dict = field(default_factory=dict)     # evidence: texts, stdout, screenshot ...

    def to_dict(self):
        d = asdict(self)
        d["artifacts"] = [str(a) for a in self.artifacts]
        return d


def tail(text: str, n: int = 6000) -> str:
    text = text or ""
    return text if len(text) <= n else "...(cut)...\n" + text[-n:]


def tool_env(extra: dict | None = None) -> dict:
    env = dict(os.environ)
    env["JAVA_HOME"] = JAVA_HOME
    env["ANDROID_HOME"] = ANDROID_HOME
    env["ANDROID_SDK_ROOT"] = ANDROID_HOME
    env["GRADLE_USER_HOME"] = GRADLE_USER_HOME
    env["CARGO_HOME"] = env.get("CARGO_HOME") or r"F:\backup\rust\cargo"
    env["RUSTUP_HOME"] = env.get("RUSTUP_HOME") or r"F:\backup\rust\rustup"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["DOTNET_CLI_TELEMETRY_OPTOUT"] = "1"
    env["DOTNET_NOLOGO"] = "1"
    if Path(r"F:\DevKit\sdk\dotnet10\dotnet.exe").exists():
        env["DOTNET_ROOT"] = r"F:\DevKit\sdk\dotnet10"
        env["DOTNET_MULTILEVEL_LOOKUP"] = "0"
    env["NO_COLOR"] = "1"
    paths = [p for p in EXTRA_PATH if Path(p).exists()]
    env["PATH"] = os.pathsep.join(paths + [env.get("PATH", "")])
    if extra:
        env.update({k: str(v) for k, v in extra.items()})
    return env


def which(name: str) -> str | None:
    return shutil.which(name, path=tool_env()["PATH"])


def run(cmd, cwd=None, timeout: int = 900, env: dict | None = None, input: str | None = None,
        shell: bool = False) -> tuple[int, str]:
    """Run a command, return (returncode, combined stdout+stderr). Never raises on failure.
    rc 124 = timeout, rc 127 = executable not found. No console window pops up."""
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    try:
        p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, env=env or tool_env(),
                           input=input, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, shell=shell, creationflags=flags)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or "") if isinstance(e.stdout, str) else ""
        return 124, out + f"\n[appforge] TIMEOUT after {timeout}s: {cmd}"
    except FileNotFoundError as e:
        return 127, f"[appforge] not found: {e}"
    except Exception as e:  # noqa: BLE001
        return 1, f"[appforge] run error: {e!r}"


def build_tools_dir() -> Path | None:
    bt = Path(ANDROID_HOME) / "build-tools"
    if not bt.exists():
        return None
    vers = sorted([d for d in bt.iterdir() if d.is_dir()],
                  key=lambda d: [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", d.name)])
    return vers[-1] if vers else None


def sdk_tool(name: str) -> str | None:
    """aapt2 / aapt / apksigner / zipalign from the newest build-tools."""
    bt = build_tools_dir()
    if not bt:
        return None
    for cand in (name + ".exe", name + ".bat", name):
        p = bt / cand
        if p.exists():
            return str(p)
    return None


def adb_path() -> str:
    for p in (Path(ANDROID_HOME) / "platform-tools" / "adb.exe",
              Path(r"F:\backup\windowsapps\installed\adb\adb.exe")):
        if p.exists():
            return str(p)
    return shutil.which("adb") or "adb"


def names(name: str) -> dict:
    """'My Cool App' -> display/slug/pkg/class tokens used in templates."""
    display = name.strip() or "App"
    words = re.findall(r"[A-Za-z0-9]+", display) or ["app"]
    slug = "-".join(w.lower() for w in words)
    ident = "".join(w.lower() for w in words)
    if ident[0].isdigit():
        ident = "app" + ident
    cls = "".join(w[:1].upper() + w[1:] for w in words)
    if cls[0].isdigit():
        cls = "App" + cls
    return {"__APP_NAME__": display, "__APP_SLUG__": slug, "__APP_IDENT__": ident,
            "__APP_CLASS__": cls, "__APP_PKG__": f"com.appforge.{ident}",
            "__APP_PKG_PATH__": f"com/appforge/{ident}"}


TEXT_EXT = {".py", ".kt", ".kts", ".java", ".xml", ".gradle", ".json", ".md", ".txt", ".toml",
            ".properties", ".js", ".mjs", ".cjs", ".ts", ".html", ".css", ".cs", ".csproj", ".sln",
            ".go", ".mod", ".rs", ".c", ".cpp", ".h", ".hpp", ".cmake", ".yml", ".yaml", ".cfg",
            ".ini", ".bat", ".cmd", ".ps1", ".sh", ".pro", ".gitignore", ".pyw", ".jsx", ".tsx", ".vue",
            ".scss", ".svg", ".webmanifest", ".resx", ".xaml", ".props", ".targets", ".editorconfig",
            ".psm1", ".psd1", ".ps1xml", ".dart", ".arb", ".swift", ".lua", ".rb", ".php", ".sql", ".iss",
            ".fxml", ".jsonc", ".env.example", ".csv", ""}


def substitute_tree(src: Path, dst: Path, mapping: dict) -> list[Path]:
    """Copy template dir src -> dst replacing tokens in text files AND in path parts.
    Binary files (gradle-wrapper.jar, icons) are copied as-is. Returns written files."""
    out = []
    src, dst = Path(src), Path(dst)
    for f in src.rglob("*"):
        if f.is_dir():
            continue
        rel = str(f.relative_to(src))
        for k, v in mapping.items():
            rel = rel.replace(k, v)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if f.suffix.lower() in TEXT_EXT and f.stat().st_size < 2_000_000:
            try:
                txt = f.read_text(encoding="utf-8")
                for k, v in mapping.items():
                    txt = txt.replace(k, v)
                target.write_text(txt, encoding="utf-8", newline="")
            except UnicodeDecodeError:
                shutil.copy2(f, target)
        else:
            shutil.copy2(f, target)
        out.append(target)
    return out


def source_files(d: Path):
    d = Path(d)
    for f in d.rglob("*"):
        if f.is_file() and not any(part in SKIP_DIRS for part in f.relative_to(d).parts[:-1]):
            if f.suffix.lower() in TEXT_EXT or f.suffix.lower() in {".png", ".jpg", ".svg", ".ico"}:
                yield f


def source_hash(d: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(source_files(d), key=lambda p: str(p).lower()):
        if f.name in ("DEMANDS.md",):
            pass
        h.update(str(f.relative_to(d)).lower().encode())
        try:
            h.update(f.read_bytes())
        except OSError:
            pass
    return h.hexdigest()[:20]


def stamp_path(d: Path) -> Path:
    return Path(d) / STAMP_DIR / "verified.json"


def write_stamp(d: Path, kind: str, results: dict):
    p = stamp_path(d)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"kind": kind, "hash": source_hash(d), "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "results": {k: (v.to_dict() if isinstance(v, Result) else v) for k, v in results.items()}}
    p.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return data


def read_stamp(d: Path) -> dict | None:
    p = stamp_path(d)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def evidence_dir(d: Path) -> Path:
    p = Path(d) / STAMP_DIR / "evidence"
    p.mkdir(parents=True, exist_ok=True)
    return p


def count_tests_in_output(text: str) -> int:
    """Best-effort count of executed tests from common runners' summaries."""
    pats = [r"(\d+) passed", r"Ran (\d+) tests?", r"Tests\s+(\d+) passed", r"Passed!\s+-\s+Failed:\s+\d+,\s+Passed:\s+(\d+)",
            r"(\d+) tests? completed", r"test result: ok\. (\d+) passed", r"# pass (\d+)", r"ok\s+\S+\s+[\d.]+s",
            r"(\d+) tests? successful", r"100% tests passed, 0 tests failed out of (\d+)"]
    total = 0
    text = re.sub(r"\[[0-9;]*[A-Za-z]", "", text or "")   # strip ANSI colours
    for p in pats:
        for m in re.finditer(p, text or ""):
            try:
                total = max(total, int(m.group(1)))
            except (IndexError, ValueError):
                total = max(total, 1)
    return total


def log(msg: str):
    print(f"[appforge] {msg}", flush=True)
