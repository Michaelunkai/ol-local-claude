"""python-cli: pip-installable Python command-line app (argparse + JSON store + unittest)."""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import sys
import sysconfig
import tempfile
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,
                    count_tests_in_output, tail, SKIP_DIRS)

KIND = "python-cli"
DESCRIPTION = "Python command-line app: pip package, argparse subcommands, JSON data file, unittest tests"
LANGUAGES = ["python"]
GUIDE = """python-cli playbook (pip package with a console command)
Layout: <pkg>/core.py = all logic (plain functions, JSON data file); <pkg>/cli.py = argparse only;
<pkg>/__main__.py = `python -m <pkg>` entry; tests/ = unittest.
Add a command: 1) core function  2) sub.add_parser(...) in build_parser()  3) elif branch in main()
  4) unittest for the core function AND one for cli main([...]).
Tests: python -m unittest discover -s tests -v   (or python -m pytest -q). 0 tests = FAIL.
Each user requirement = one DEMANDS.md line with a command whose output proves it, e.g.
  - [ ] Adds a task | run: "python -m <pkg> add milk" => "Added"
Output must be real and readable. Errors go to stderr and return exit code 1. Never print placeholders.
Data file: JSON in the data dir (--data-dir, env <PKG>_HOME in capitals, or home folder).
Pitfalls: do not import tkinter/PySide/PyQt (that is a GUI app, not this kind). Keep the package
folder name lowercase letters/digits only. Tests must pass --data-dir to a temp folder.
"""
PY = sys.executable
GUI_RE = re.compile(r"^\s*(?:import|from)\s+(?:tkinter|PySide\d?|PyQt\d?)\b", re.M)
MAIN_RE = re.compile(r"""if\s+__name__\s*==\s*["']__main__["']""")
PLACEHOLDERS = ("Hello World", "TODO", "Lorem")


def _read(f: Path) -> str:
    try:
        return Path(f).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _files(d: Path, pattern: str):
    d = Path(d)
    for f in d.rglob(pattern):
        if not any(part in SKIP_DIRS for part in f.relative_to(d).parts[:-1]):
            yield f


def _layout(d: Path) -> tuple[str | None, str]:
    """(package folder, console command name). Command falls back to the package name."""
    d = Path(d)
    pkg = None
    if d.is_dir():
        for p in sorted(d.iterdir()):
            if (p.is_dir() and p.name not in SKIP_DIRS and p.name != "tests"
                    and (p / "__init__.py").exists() and (p / "cli.py").exists()):
                pkg = p.name
                break
    slug = None
    m = re.search(r"\[project\.scripts\]\s*\n\s*([A-Za-z0-9_.-]+)\s*=", _read(d / "pyproject.toml"))
    if m:
        slug = m.group(1)
    return pkg, slug or (pkg or "app").replace("_", "-")


def _commands(d: Path) -> list:
    """Extra smoke commands from .appforge.json {"smoke": [[args...], ...]}; default is no args."""
    try:
        seq = json.loads(_read(Path(d) / ".appforge.json")).get("smoke")
    except (ValueError, AttributeError):
        seq = None
    if isinstance(seq, list) and seq:
        return [list(map(str, c)) if isinstance(c, list) else shlex.split(str(c)) for c in seq]
    return [[]]


def _in_venv() -> bool:
    return sys.prefix != sys.base_prefix


def _externally_managed() -> bool:
    """PEP 668 marker (uv / distro Pythons): plain pip install is refused without an override."""
    return (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").exists() and not _in_venv()


def detect(d: Path) -> int:
    d = Path(d)
    if not d.is_dir():
        return 0
    files = list(_files(d, "*.py"))
    if (d / "pyproject.toml").exists() or (d / "setup.py").exists():
        if any(GUI_RE.search(_read(f)) for f in files):
            return 0
        return 50 if files else 0
    if any(MAIN_RE.search(_read(f)) for f in files):
        return 20
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        written = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(repr(e)))
    return Result(True, f"python-cli project created ({len(written)} files)",
                  artifacts=[])


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    pkg, slug = _layout(d)
    if not pkg:
        return Result(False, "no package folder found (need <pkg>/__init__.py and <pkg>/cli.py)")
    rc, out = run([PY, "-m", "compileall", "-q", "."], cwd=d, timeout=300)
    if rc != 0:
        return Result(False, "compileall failed: a .py file has a syntax error (see log)", tail(out))
    rc2, out2 = run([PY, "-c", f"import {pkg}, {pkg}.cli, {pkg}.core"], cwd=d, timeout=120)
    if rc2 != 0:
        return Result(False, f"import {pkg} failed (see log)", tail(out + out2))
    return Result(True, f"compiled and imported {pkg}", tail(out + out2), artifacts=[d / pkg])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    rc0, _ = run([PY, "-c", "import pytest"], cwd=d, timeout=60)
    if rc0 == 0:
        runner, cmd = "pytest", [PY, "-m", "pytest", "-q", "tests"]
    else:
        runner, cmd = "unittest", [PY, "-m", "unittest", "discover", "-s", "tests", "-v"]
    no_files = not (d / "tests").is_dir() or not any((d / "tests").glob("test_*.py"))
    if no_files:
        return Result(False, "0 tests ran: write tests in tests/test_*.py (at least one per demand), "
                             "then run appforge verify again", details={"tests": 0})
    rc, out = run(cmd, cwd=d, timeout=300)
    n = count_tests_in_output(out)
    if rc in (4, 5) or (rc != 0 and n == 0 and "collected 0" in out):
        return Result(False, "0 tests ran: write tests in tests/test_*.py (at least one per demand), "
                             "then run appforge verify again", tail(out), details={"tests": 0})
    if rc != 0:
        return Result(False, f"tests failed with {runner} (exit {rc}): read the FAIL/ERROR lines",
                      tail(out), details={"tests": n})
    if n == 0:
        return Result(False, "0 tests ran - tests/ must contain test methods", tail(out),
                      details={"tests": 0})
    return Result(True, f"{n} tests passed ({runner})", tail(out), details={"tests": n})


def _exercise(prefix: list, d: Path, env_var: str, data_dir: Path, cmds: list) -> Result:
    """Run `<prefix> --help`, then each smoke command. HOME/APPDATA/etc point into a throwaway
    temp dir that is deleted afterwards, so the app never touches the user's real data."""
    home = Path(tempfile.mkdtemp(prefix="af-home-"))
    try:
        app_data = home / "data"
        app_data.mkdir(parents=True, exist_ok=True)
        iso = {"HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(home / "AppData" / "Roaming"),
               "LOCALAPPDATA": str(home / "AppData" / "Local"), env_var: str(app_data)}
        env = tool_env(iso)
        shown = []
        for args in [["--help"]] + cmds:
            label = " ".join(args) or "(no args)"
            rc, out = run(prefix + args, cwd=d, env=env, timeout=60)
            shown.append(f"$ {label}\n{out.strip()}")
            text = "\n".join(shown)
            if rc != 0:
                return Result(False, f"`{label}` exited with code {rc}: fix the crash or the error exit",
                              tail(text), details={"stdout": text})
            if "Traceback" in out:
                return Result(False, f"`{label}` printed a Python traceback (crash)", tail(text),
                              details={"stdout": text})
            if not out.strip():
                return Result(False, f"`{label}` printed nothing - users would see an empty result",
                              tail(text), details={"stdout": text})
        text = "\n".join(shown)
        return Result(True, f"{len(shown)} commands ran clean (isolated data)", tail(text),
                      details={"stdout": text})
    finally:
        shutil.rmtree(home, ignore_errors=True)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    pkg, slug = _layout(d)
    if not pkg:
        return Result(False, "smoke: no package folder found")
    env_var = pkg.upper() + "_HOME"
    return _exercise([PY, "-m", pkg], d, env_var, evidence_dir(d) / "smoke-data", _commands(d))


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    pkg, slug = _layout(d)
    if not pkg:
        return Result(False, "no package folder found (need <pkg>/__init__.py and <pkg>/cli.py)",
                      details={"command": slug})
    cmd = [PY, "-m", "pip", "install", "--no-deps", "--force-reinstall"]
    if not _in_venv():
        cmd.append("--user")
    if _externally_managed():
        # Only the user site-packages is written (--user), so the PEP 668 override is limited to that.
        cmd.append("--break-system-packages")
    rc, out = run(cmd + ["."], cwd=d, timeout=900)
    if rc != 0:
        return Result(False, f"pip install failed (exit {rc}): read the pip error in the log",
                      tail(out), details={"command": slug})
    return Result(True, f"pip installed {slug} (command `{slug}`)", tail(out),
                  details={"command": slug, "package": pkg})


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    pkg, slug = _layout(d)
    if not pkg:
        return Result(False, "no package folder found", details={})
    exe = shutil.which(slug, path=tool_env()["PATH"])
    scripts = [Path(sysconfig.get_path("scripts"))]
    if not _in_venv():
        scripts.insert(0, Path(sysconfig.get_path("scripts", "nt_user" if os.name == "nt" else "posix_user")))
    if not exe:
        for sdir in scripts:
            for cand in (sdir / (slug + ".exe"), sdir / slug):
                if cand.exists():
                    exe = str(cand)
                    break
            if exe:
                break
    if not exe:
        return Result(False, f"`{slug}` not on PATH and not in {scripts[0]}: pip did not create the command",
                      details={"command": slug})
    res = _exercise([exe], d, pkg.upper() + "_HOME", evidence_dir(d) / "installed-data", _commands(d))
    script_dir = Path(exe).parent
    on_path = any(p and Path(p).resolve() == script_dir.resolve()
                  for p in os.environ.get("PATH", "").split(os.pathsep))
    shim = "script folder already on PATH"
    if not on_path:
        try:
            import win_install as wi  # shared helper, optional
        except Exception:  # noqa: BLE001
            wi = None
        if wi is not None and hasattr(wi, "install_cli"):
            try:
                r = wi.install_cli(slug, exe)
                shim = f"win_install shim: {getattr(r, 'summary', r)}"
            except Exception as e:  # noqa: BLE001
                shim = f"win_install shim failed: {e!r}"
        else:
            shim = f"{script_dir} not on PATH and no win_install.install_cli; use the full path {exe}"
    res.details.update({"command": slug, "command_path": exe, "shim": shim})
    res.summary = f"`{slug}` at {exe}: {res.summary}"
    return res


def rollback(d: Path, opts: dict) -> Result:
    _, slug = _layout(Path(d))
    cmd = [PY, "-m", "pip", "uninstall", "-y", slug]
    if _externally_managed():
        cmd.append("--break-system-packages")
    rc, out = run(cmd, cwd=d, timeout=300)
    shim_note = ""
    try:
        import win_install as wi  # optional shared helper
        if hasattr(wi, "uninstall_cli"):
            r = wi.uninstall_cli(slug)
            shim_note = f"; shim removal: {getattr(r, 'summary', r)}"
    except Exception as e:  # noqa: BLE001
        shim_note = f"; shim removal skipped: {e!r}"
    return Result(rc == 0, f"pip uninstall -y {slug}: exit {rc}{shim_note}", tail(out))


def smells(d: Path) -> Result:
    d = Path(d)
    pkg, _ = _layout(d)
    problems = []
    if not pkg:
        problems.append("no package folder: create <pkg>/__init__.py and <pkg>/cli.py")
    if not re.search(r"\[project\.scripts\]\s*\n\s*[A-Za-z0-9_.-]+\s*=", _read(d / "pyproject.toml")):
        problems.append("pyproject.toml needs a [project.scripts] console command")
    for f in [*_files(d, "*.py"), *_files(d, "*.md")]:
        txt = _read(f)
        for word in PLACEHOLDERS:
            if word in txt:
                problems.append(f"{f.relative_to(d)} contains placeholder text '{word}'")
    core = d / pkg / "core.py" if pkg else None
    if core and core.exists():
        n = len(re.findall(r"^(?:def|class) ", _read(core), re.M))
        if n < 3:
            problems.append(f"{pkg}/core.py has {n} function(s): put the real logic there")
    if problems:
        return Result(False, f"{len(problems)} problem(s) found", "\n".join(problems[:30]))
    return Result(True, "no placeholder text; console command and core logic present")
