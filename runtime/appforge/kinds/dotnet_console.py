"""kind dotnet-console: C# command-line app on .NET (publish win-x64 exe, xunit tests, PATH shim)."""
from __future__ import annotations

import importlib
import os
import re
import shutil
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,
                    count_tests_in_output, tail, source_files, SKIP_DIRS)

KIND = "dotnet-console"
DESCRIPTION = "C# command-line app on .NET (dotnet publish win-x64 exe, xunit tests, command on PATH)"
LANGUAGES = ["csharp"]
GUIDE = """DOTNET-CONSOLE PLAYBOOK
Layout: src/<App>/Program.cs (dispatch + console I/O only), src/<App>/Core/*.cs (pure logic),
tests/<App>.Tests/*.cs (xunit). Build: dotnet publish; the exe is publish/<slug>.exe.
Start: appforge new dotnet-console "<Name>" --dir <dir>. It already builds, tests and runs.
Add a command: 1) logic method in Core/Store.cs, 2) [Fact] test in StoreTests.cs,
  3) case "name": in Program.Run returning an exit code, 4) test via Program.Run in ProgramTests.cs,
  5) add the line to PrintUsage so help shows it.
Rules: print results with output.WriteLine; print errors with error.WriteLine and return 2 (usage)
  or 1 (runtime). Never leave Console.WriteLine calls in Core. Never print stack traces.
Data: env var APPFORGE_DATA_FILE overrides the JSON file path (smoke tests use a temp file).
Pitfalls: no placeholder text, no NotImplementedException, no TODO. Each demand needs a test.
DEMANDS.md examples (run: is relative to the project dir):
  - [ ] Help lists commands | run: "publish/<slug>.exe help" => "Commands:"
  - [ ] Add then list | run: "publish/<slug>.exe add milk" => "Added #1"
  - [ ] Done marks item | out: "\\[x\\] 1"
Verify with: appforge verify <dir>   (must PASS before appforge install)."""

SHIM_MARK = "rem appforge-shim"
_PLACEHOLDER_RE = re.compile(r"Hello,? World|\bTODO\b|Lorem ipsum|NotImplementedException", re.I)


DOTNET_ROOTS = [r"F:\DevKit\sdk\dotnet10", r"C:\Program Files\dotnet"]


def _dotnet_root() -> Path:
    """First dotnet install whose SDK is intact (Sdks/Microsoft.NET.Sdk present).
    The Program Files dotnet install on this PC has lost its Sdks folders, so it is skipped."""
    for r in DOTNET_ROOTS:
        root = Path(r)
        if any((root / "sdk").glob("*/Sdks/Microsoft.NET.Sdk")):
            return root
    return Path(DOTNET_ROOTS[-1])


def _dotnet_cmd() -> list:
    return [str(_dotnet_root() / "dotnet.exe")]


def _dotnet_env() -> dict:
    env = tool_env()
    root = _dotnet_root()
    env["DOTNET_ROOT"] = str(root)
    env["PATH"] = str(root) + os.pathsep + env.get("PATH", "")
    return env


def _read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _app_csproj(d: Path) -> Path | None:
    for p in sorted(Path(d).glob("src/*/*.csproj")):
        return p
    return None


def _test_csproj(d: Path) -> Path | None:
    for p in sorted(Path(d).glob("tests/*/*.csproj")):
        return p
    return None


def _slug(d: Path) -> str:
    proj = _app_csproj(d)
    if proj:
        m = re.search(r"<AssemblyName>\s*([^<]+?)\s*</AssemblyName>", _read(proj))
        if m:
            return m.group(1)
        return proj.parent.name
    return Path(d).name


def _published_exe(d: Path, build_res: Result | None) -> Path | None:
    if build_res:
        for a in build_res.artifacts or []:
            p = Path(str(a))
            if p.suffix.lower() == ".exe" and p.exists():
                return p
    cand = Path(d) / "publish" / f"{_slug(d)}.exe"
    return cand if cand.exists() else None


def _install_dir(slug: str) -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Programs" / "AppForge" / slug


def _shim_path(slug: str) -> Path:
    return Path.home() / ".local" / "bin" / f"{slug}.cmd"


def _count_pass_fail(out: str) -> tuple[int, int]:
    passed = max([int(x) for x in re.findall(r"Passed:\s*(\d+)", out)] or [0])
    failed = max([int(x) for x in re.findall(r"Failed:\s*(\d+)", out)] or [0])
    if passed == 0:
        passed = count_tests_in_output(out)
    return passed, failed


def detect(d: Path) -> int:
    d = Path(d)
    for p in d.rglob("*.csproj"):
        if any(part in SKIP_DIRS for part in p.relative_to(d).parts):
            continue
        txt = _read(p)
        if re.search(r"<OutputType>\s*Exe\s*</OutputType>", txt, re.I) and \
                not re.search(r"UseWindowsForms|UseWPF", txt):
            return 50
    return 0


def scaffold(name: str, d: Path, opts: dict):
    try:
        files = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
        return Result(True, f"scaffolded {len(files)} files from templates/{KIND}",
                      artifacts=[str(f) for f in files])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    proj = _app_csproj(d)
    if proj is None:
        return Result(False, "no src/<App>/<App>.csproj found - the project layout is wrong")
    pub = d / "publish"
    rc, out = run(_dotnet_cmd() + ["publish", str(proj), "-c", "Release", "-r", "win-x64",
                   "--self-contained", "false", "-nologo", "-o", str(pub)], cwd=d, timeout=900,
                  env=_dotnet_env())
    exe = pub / f"{_slug(d)}.exe"
    if rc != 0 or not exe.exists():
        return Result(False, f"dotnet publish failed (rc {rc}) - read the compiler errors below",
                      log=tail(out))
    return Result(True, f"published {exe.name} to publish/", log=tail(out), artifacts=[str(exe)])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    tproj = _test_csproj(d)
    if tproj is None:
        return Result(False, "no tests/<App>.Tests/*.csproj found", details={"tests": 0})
    rc, out = run(_dotnet_cmd() + ["test", str(tproj), "-nologo"], cwd=d, timeout=900, env=_dotnet_env())
    passed, failed = _count_pass_fail(out)
    details = {"tests": passed, "failed": failed, "rc": rc}
    if failed or rc != 0 or passed == 0:
        if passed == 0 and not failed and rc == 0:
            why = "0 tests ran - add real tests"
        elif failed:
            why = f"{failed} test(s) failed - read the assertion output below"
        else:
            why = f"dotnet test failed (rc {rc})"
        return Result(False, f"{passed} passed, {failed} failed: {why}", log=tail(out), details=details)
    return Result(True, f"{passed} passed, 0 failed", log=tail(out), details=details)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    exe = _published_exe(d, build_res)
    if exe is None:
        return Result(False, "no published exe to run - build must pass first")
    data_dir = evidence_dir(d) / "smoke-data"
    shutil.rmtree(data_dir, ignore_errors=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    env = tool_env({"APPFORGE_DATA_FILE": str(data_dir / "items.json")})
    chunks, codes = [], []
    for args in (["help"], ["add", "smoke test item"], ["list"]):
        rc, out = run([str(exe), *args], cwd=d, timeout=60, env=env)
        codes.append(rc)
        chunks.append(f"$ {exe.name} {' '.join(args)}  (exit {rc})\n{out}")
        if rc != 0:
            return Result(False, f"'{' '.join(args)}' exited {rc}", log=tail("\n".join(chunks)),
                          details={"stdout": "\n".join(chunks), "exit_codes": codes})
        if "Unhandled exception" in out:
            return Result(False, f"'{' '.join(args)}' crashed with an unhandled exception",
                          log=tail("\n".join(chunks)), details={"stdout": "\n".join(chunks)})
        if not out.strip():
            return Result(False, f"'{' '.join(args)}' printed nothing", log=tail("\n".join(chunks)),
                          details={"stdout": "\n".join(chunks)})
    stdout = "\n".join(chunks)
    return Result(True, "help / add / list all exit 0 with output", log=tail(stdout),
                  details={"stdout": stdout, "exit_codes": codes})


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    slug = _slug(d)
    exe = _published_exe(d, build_res)
    if exe is None:
        return Result(False, "no publish/<slug>.exe - run appforge verify first")
    shim = _shim_path(slug)
    if shim.exists() and SHIM_MARK not in _read(shim):
        return Result(False, f"refusing to overwrite {shim}: it is not an appforge shim")
    dest = _install_dir(slug)
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(exe.parent, dest)
    installed_exe = dest / exe.name
    shim.parent.mkdir(parents=True, exist_ok=True)
    text = f"@echo off\r\n{SHIM_MARK}\r\n\"{installed_exe}\" %*\r\n"
    try:
        wi = importlib.import_module("win_install")
    except Exception:  # noqa: BLE001
        wi = None
    if wi is not None and hasattr(wi, "install_cli"):
        try:
            wi.install_cli(slug, str(installed_exe))
        except Exception:  # noqa: BLE001
            pass
    if not shim.exists():
        with open(shim, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
    if SHIM_MARK not in _read(shim):
        return Result(False, f"shim {shim} does not look like an appforge shim after install")
    return Result(True, f"installed {slug} to {dest} and shim {shim}",
                  artifacts=[str(dest), str(shim)],
                  details={"install_dir": str(dest), "shim": str(shim), "exe": str(installed_exe)})


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    slug = _slug(d)
    shim = _shim_path(slug)
    if not shim.exists():
        return Result(False, f"shim missing: {shim}")
    rc, out = run(["cmd", "/c", str(shim), "help"], cwd=d, timeout=60)
    if rc != 0 or "Unhandled exception" in out or not out.strip():
        return Result(False, f"installed '{slug} help' failed (rc {rc})", log=tail(out),
                      details={"stdout": out})
    return Result(True, f"installed '{slug} help' exit 0 with output", log=tail(out),
                  details={"stdout": out, "installed": True, "shim": str(shim)})


def rollback(d: Path, opts: dict) -> Result:
    d = Path(d)
    slug = _slug(d)
    shim = _shim_path(slug)
    removed = []
    if shim.exists() and SHIM_MARK in _read(shim):
        shim.unlink()
        removed.append(str(shim))
    dest = _install_dir(slug)
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
        removed.append(str(dest))
    return Result(True, "rolled back: " + (", ".join(removed) if removed else "nothing to remove"))


def smells(d: Path) -> Result:
    d = Path(d)
    hits = []
    n_cs = 0
    for f in source_files(d):
        if f.suffix.lower() not in (".cs", ".md"):
            continue
        if f.suffix.lower() == ".cs":
            n_cs += 1
        for i, line in enumerate(_read(f).splitlines(), 1):
            if _PLACEHOLDER_RE.search(line):
                hits.append(f"{f.relative_to(d)}:{i}: {line.strip()[:120]}")
    if n_cs == 0:
        return Result(False, "no .cs files - empty project")
    if hits:
        return Result(False, f"placeholder code found in {len(hits)} place(s)",
                      log="\n".join(hits[:30]))
    return Result(True, f"{n_cs} C# files, no placeholder text")
