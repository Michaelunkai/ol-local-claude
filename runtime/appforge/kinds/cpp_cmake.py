"""cpp-cmake kind: C++17 command-line app built with MinGW-w64 g++ and CMake (Ninja or MinGW Makefiles)."""
import os
import re
import shutil
from pathlib import Path

from common import Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir, count_tests_in_output, tail, which

KIND = "cpp-cmake"
DESCRIPTION = "C++17 command-line app: CMake + MinGW-w64 g++, library + tests, static exe, PATH shim"
LANGUAGES = ["c++"]
GUIDE = """cpp-cmake playbook (C++17 CLI, MinGW-w64 g++ + CMake):
LAYOUT: src/store.hpp+store.cpp = pure logic (library target __APP_IDENT___core, no I/O).
        src/main.cpp = argument parsing and file I/O. tests/test_store.cpp = tests.
        CMakeLists.txt: add_library, add_executable(<slug> src/main.cpp), add_executable(<slug>-tests ...).
ADD LOGIC: put the function in the library (store.cpp), declare it in store.hpp, add a test_ function
        in tests/test_store.cpp and one row in cases[]. Add any new .cpp to add_library() in CMakeLists.txt.
ADD A COMMAND: cmd_<name>() in main.cpp, one `if (cmd == "<name>")` line in main(), a line in print_help().
TESTS: the runner prints "N tests passed" and returns 1 on failure. Build with `appforge verify`.
RULES: C++17 only. Use <filesystem>, <fstream>, <cstdlib>. No MSVC-only headers (conio.h, windows.h
        only if you really need it). Do not use std::format (not in this g++ C++17 mode).
        Do not leave placeholder text, TODO comments or empty commands. Every command must print real output.
COMPILER ERRORS: read the FIRST "error:" line in the log, open that file at that line, fix it, rebuild.
        "undefined reference" = a .cpp is missing from add_library()/add_executable() in CMakeLists.txt.
RUN: build/<slug>.exe help. Data file: $APPFORGE_DATA_DIR/tasks.txt (smoke tests set this).
DEMANDS examples:  - [ ] Help | out: "(?i)usage"
                   - [ ] Add works | run: "build/<slug>.exe add milk" => "Added"
                   - [ ] List shows it | run: "build/<slug>.exe list" => "milk"
"""

_GEN_CANDIDATES = ("Ninja", "MinGW Makefiles")
_SHIM_MARK = "appforge-shim"
_ERR_RE = re.compile(r"error|undefined reference|FAILED|No such file", re.IGNORECASE)


def _slug(d: Path) -> str | None:
    try:
        txt = (Path(d) / "CMakeLists.txt").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r"add_executable\(\s*([\w-]+)\s+src/main\.cpp\s*\)", txt)
    return m.group(1) if m else None


def _generator() -> str:
    # Ninja is preferred when present; otherwise MinGW Makefiles (mingw32-make from the winlibs bin dir).
    if which("ninja"):
        return "Ninja"
    return "MinGW Makefiles"


def _errors(out: str) -> str:
    lines = [ln for ln in (out or "").splitlines() if _ERR_RE.search(ln)]
    return "\n".join(lines[:40])


def _exe(d: Path, build_res=None) -> Path | None:
    if build_res is not None and getattr(build_res, "artifacts", None):
        return Path(build_res.artifacts[0])
    slug = _slug(d)
    return (Path(d) / "build" / f"{slug}.exe") if slug else None


def _isolated_env(data: Path) -> dict:
    # System dirs only: proves the exe runs without the MinGW bin dir (static link check).
    env = dict(os.environ)
    env["PATH"] = r"C:\Windows\System32;C:\Windows"
    env["APPFORGE_DATA_DIR"] = str(data)
    return env


def _install_paths(slug: str) -> tuple[Path, Path]:
    local = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    dest = local / "Programs" / "AppForge" / slug
    shim = Path.home() / ".local" / "bin" / f"{slug}.cmd"
    return dest, shim


def detect(d: Path) -> int:
    return 60 if (Path(d) / "CMakeLists.txt").exists() else 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        files = substitute_tree(TEMPLATES / KIND, d, names(name))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")
    return Result(True, f"scaffolded {len(files)} files from templates/{KIND}",
                  artifacts=[str(f) for f in files])


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    slug = _slug(d)
    if not slug:
        return Result(False, "CMakeLists.txt has no `add_executable(<slug> src/main.cpp)` line")
    gen = _generator()
    bd = d / "build"
    rc, out = run(["cmake", "-S", str(d), "-B", str(bd), "-G", gen, "-DCMAKE_BUILD_TYPE=Release"],
                  cwd=d, timeout=600)
    if rc != 0:
        return Result(False, f"cmake configure failed (generator {gen}, rc={rc}). Fix CMakeLists.txt.",
                      tail(_errors(out) + "\n" + out))
    rc2, out2 = run(["cmake", "--build", str(bd), "-j"], cwd=d, timeout=900)
    if rc2 != 0:
        return Result(False, "compile/link failed. Fix the FIRST error below, then verify again.",
                      tail(_errors(out2) + "\n----\n" + out2))
    exe = bd / f"{slug}.exe"
    if not exe.exists():
        return Result(False, f"build ok but {exe.name} is missing - check add_executable in CMakeLists.txt",
                      tail(out2))
    return Result(True, f"built {exe.name} with {gen}", tail(out2, 2000), artifacts=[str(exe.resolve())])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    slug = _slug(d) or ""
    bd = d / "build"
    rc, out = run(["ctest", "--test-dir", str(bd), "--output-on-failure"], cwd=d, timeout=600)
    # CMake 3.20+ prints "100% tests passed, 0 tests failed out of 1" or "100% tests passed out of 1"
    m = re.search(r"(\d+)% tests passed(?:, (\d+) tests failed)? out of (\d+)", out or "")
    if not m:
        return Result(False, "ctest printed no summary. Run build first; check add_test in CMakeLists.txt.",
                      tail(out))
    failed, total = int(m.group(2) or 0), int(m.group(3))
    runner = bd / f"{slug}-tests.exe"
    if not runner.exists():
        return Result(False, f"{runner.name} missing - check add_executable(<slug>-tests ...)", tail(out))
    rc_t, out_t = run([str(runner)], cwd=d, timeout=120)
    mt = re.search(r"(\d+) tests? passed", out_t or "")  # runner prints "N tests passed"
    n = int(mt.group(1)) if mt else count_tests_in_output(out_t)
    if rc != 0 or rc_t != 0 or failed or total == 0 or n == 0:
        return Result(False, f"tests FAILED (ctest failed={failed}, runner rc={rc_t}, tests={n}). "
                      "Read the FAILED lines, fix the code, run verify again.",
                      tail(_errors(out_t) + "\n" + out + "\n" + out_t), details={"tests": n})
    return Result(True, f"{n} tests passed (ctest: {total} test, 0 failed)", tail(out_t, 2000),
                  details={"tests": n})


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    exe = _exe(d, build_res)
    if exe is None or not exe.exists():
        return Result(False, "exe not found - build first")
    data = evidence_dir(d) / "smoke-data"
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True, exist_ok=True)
    env = _isolated_env(data)
    stdout_parts, log_parts = [], []
    for args in (["help"], ["list"]):
        rc, out = run([str(exe)] + args, cwd=d, env=env, timeout=60)
        log_parts.append(f"$ {exe.name} {' '.join(args)} (rc={rc})\n{out}")
        if rc != 0:
            return Result(False, f"`{exe.name} {args[0]}` exited rc={rc}; the app crashed or failed to start",
                          tail("\n".join(log_parts)))
        if not (out or "").strip():
            return Result(False, f"`{exe.name} {args[0]}` printed nothing - the app shows no output",
                          tail("\n".join(log_parts)))
        stdout_parts.append(out.strip())
    return Result(True, f"{exe.name} help + list ran OK with no MinGW dir on PATH (static link ok)",
                  tail("\n".join(log_parts), 2000),
                  details={"stdout": "\n".join(stdout_parts), "texts": [], "screenshot": None})


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    slug = _slug(d)
    exe = _exe(d, build_res)
    if not slug or exe is None or not exe.exists():
        return Result(False, "exe not found - build first")
    dest, shim = _install_paths(slug)
    if shim.exists() and _SHIM_MARK not in shim.read_text(encoding="utf-8", errors="replace"):
        return Result(False, f"refusing to overwrite {shim}: it is not an appforge shim. Pick another name.")
    try:
        dest.mkdir(parents=True, exist_ok=True)
        target = dest / exe.name
        shutil.copy2(exe, target)
        shim.parent.mkdir(parents=True, exist_ok=True)
        shim.write_text(f"@echo off\r\nrem {_SHIM_MARK}\r\n\"{target}\" %*\r\n", encoding="ascii")
    except OSError as e:
        return Result(False, f"install failed: {e!r}")
    return Result(True, f"installed {target} + PATH shim {shim}",
                  artifacts=[str(target), str(shim)], details={"installed_dir": str(dest), "shim": str(shim)})


def post_install(d: Path, opts: dict) -> Result:
    slug = _slug(Path(d))
    if not slug:
        return Result(False, "no app slug in CMakeLists.txt")
    dest, shim = _install_paths(slug)
    if not shim.exists():
        return Result(False, f"shim {shim} missing after install")
    data = evidence_dir(Path(d)) / "install-data"
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir(parents=True, exist_ok=True)
    env = _isolated_env(data)
    parts, log_parts = [], []
    for args in (["help"], ["list"]):
        rc, out = run(["cmd", "/c", str(shim)] + args, cwd=dest, env=env, timeout=60)
        log_parts.append(f"$ {slug}.cmd {args[0]} (rc={rc})\n{out}")
        if rc != 0 or not (out or "").strip():
            return Result(False, f"installed `{slug}.cmd {args[0]}` failed (rc={rc}) or printed nothing",
                          tail("\n".join(log_parts)))
        parts.append(out.strip())
    return Result(True, f"installed {slug}.cmd runs help + list", tail("\n".join(log_parts), 2000),
                  details={"stdout": "\n".join(parts), "texts": [], "screenshot": None})


def rollback(d: Path, opts: dict) -> Result:
    slug = _slug(Path(d))
    if not slug:
        return Result(True, "nothing to roll back (no slug)")
    dest, shim = _install_paths(slug)
    notes = []
    try:
        if shim.exists() and _SHIM_MARK in shim.read_text(encoding="utf-8", errors="replace"):
            shim.unlink()
            notes.append(f"removed {shim}")
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
            notes.append(f"removed {dest}")
    except OSError as e:
        return Result(False, f"rollback error: {e!r}")
    return Result(True, "; ".join(notes) or "nothing installed to roll back")


def smells(d: Path) -> Result:
    d = Path(d)
    bad = []
    for f in list((d / "src").glob("*.[ch]pp")) + list((d / "tests").glob("*.cpp")):
        txt = f.read_text(encoding="utf-8", errors="replace")
        for word in ("TODO", "Hello World", "Lorem"):
            if word in txt:
                bad.append(f"{f.name} contains '{word}'")
    if not (d / "tests").exists() or not list((d / "tests").glob("*.cpp")):
        bad.append("no tests/*.cpp found")
    if bad:
        return Result(False, "; ".join(bad), "\n".join(bad))
    return Result(True, "no placeholder text; tests present")
