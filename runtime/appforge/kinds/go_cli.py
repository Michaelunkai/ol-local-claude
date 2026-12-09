"""appforge kind `go-cli`: Go command-line app, standard library only, builds offline.

Template: templates/go-cli/ (go.mod, main.go, store.go, store_test.go, main_test.go, README.md).
Toolchain: go is found through common.tool_env() PATH (scoop go/current/bin). GOTOOLCHAIN=local
stops go from trying to download a toolchain.
"""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, which, tail,
                    source_files)

KIND = "go-cli"
DESCRIPTION = "Go command-line app (std library, offline build, tests, install shim)"
LANGUAGES = ["go"]
GUIDE = """GO CLI PLAYBOOK (kind go-cli)
Layout: go.mod (module = slug), main.go (run() dispatches commands, main() only wires I/O),
store.go (pure logic + JSON file load/save), store_test.go + main_test.go (testing package).
Rules: standard library only. Use `go get` only if the std lib truly cannot do it.
Add a feature in this order:
 1. Logic in store.go. Add a table test case in store_test.go for each demand (input -> output).
 2. Add a `case` in run() in main.go and a line in the usage text.
 3. Add a test in main_test.go that calls run(args, &buf, dir) and checks buf for the exact text.
 4. Run: go vet ./...   then   go test -v ./...   (must show --- PASS lines, no FAIL).
Compiler errors: read the first error line (file:line: message), fix that line, run again.
Data: tests must use t.TempDir(); the app reads APP_DATA_DIR for its data folder.
Demand lines for this kind, for example:
  - [ ] Adds a task | run: "bin/<slug>.exe add milk" => "Added"
  - [ ] Lists tasks | run: "bin/<slug>.exe list" => "milk"
  - [ ] Shows usage | out: "(?i)usage"
Never leave placeholder output, TODO comments, or panic("not implemented").
Verify = build + test + smoke (help and list) + demands. Fix each FAIL, then appforge verify again."""

_BANNED = ["Hello World", "TODO", "Lorem", 'panic("not implemented")']


def _go() -> str | None:
    return which("go")


def _genv(extra: dict | None = None) -> dict:
    e = {"GOTOOLCHAIN": "local", "CGO_ENABLED": "0"}
    e.update(extra or {})
    return tool_env(e)


def _slug(d: Path) -> str:
    try:
        m = re.search(r"^module\s+(\S+)", (Path(d) / "go.mod").read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1).split("/")[-1]
    except OSError:
        pass
    return names(Path(d).name)["__APP_SLUG__"]


def _exe(d: Path, slug: str, build_res: Result | None) -> Path:
    arts = list(build_res.artifacts) if build_res and build_res.artifacts else []
    if arts:
        p = Path(arts[0])
        return p if p.is_absolute() else Path(d) / p
    return Path(d) / "bin" / f"{slug}.exe"


def _paths(slug: str) -> tuple[Path, Path]:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    dest_dir = Path(local) / "Programs" / "AppForge" / slug
    shim = Path.home() / ".local" / "bin" / f"{slug}.cmd"
    return dest_dir, shim


def detect(d: Path) -> int:
    return 60 if (Path(d) / "go.mod").exists() else 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        files = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
        return Result(True, f"scaffolded {len(files)} files from templates/{KIND}",
                      artifacts=[str(f) for f in files])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")


def build(d: Path, opts: dict) -> Result:
    go = _go()
    if not go:
        return Result(False, "go toolchain not found (expected scoop go/current/bin on PATH)")
    d = Path(d)
    rc, out = run([go, "vet", "./..."], cwd=d, env=_genv(), timeout=300)
    if rc != 0:
        return Result(False, "go vet failed - fix the reported lines", tail(out))
    slug = _slug(d)
    exe = d / "bin" / f"{slug}.exe"
    exe.parent.mkdir(parents=True, exist_ok=True)
    rc, out2 = run([go, "build", "-o", str(exe), "."], cwd=d, env=_genv(), timeout=300)
    if rc != 0 or not exe.exists():
        return Result(False, "go build failed - fix the compiler errors", tail(out + out2))
    rel = f"bin/{slug}.exe"
    return Result(True, f"go vet ok; built {rel}", tail(out2 or "build ok"), artifacts=[rel])


def test(d: Path, opts: dict) -> Result:
    go = _go()
    if not go:
        return Result(False, "go toolchain not found")
    rc, out = run([go, "test", "-v", "./..."], cwd=Path(d), env=_genv(), timeout=600)
    passes = len(re.findall(r"^\s*--- PASS", out, re.M))
    failed = "FAIL" in out or rc != 0
    details = {"tests": passes}
    if failed:
        return Result(False, f"tests failed ({passes} passed) - read the --- FAIL lines",
                      tail(out), details=details)
    if passes == 0:
        return Result(False, "0 tests ran - add *_test.go tests", tail(out), details=details)
    return Result(True, f"{passes} tests passed", tail(out), details=details)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    exe = _exe(d, _slug(d), build_res)
    if not exe.exists():
        return Result(False, f"built binary missing: {exe}")
    tmp = tempfile.mkdtemp(prefix="af-gocli-")
    chunks = []
    try:
        env = _genv({"APP_DATA_DIR": tmp})
        for args in (["help"], ["list"]):
            rc, out = run([str(exe)] + args, cwd=d, env=env, timeout=60)
            chunks.append(f"$ {exe.name} {' '.join(args)} (rc={rc})\n{out}")
            if rc != 0:
                return Result(False, f"`{' '.join(args)}` exited {rc}", tail("\n".join(chunks)),
                              details={"stdout": "\n".join(chunks)})
            if "panic:" in out:
                return Result(False, f"`{' '.join(args)}` panicked", tail(out),
                              details={"stdout": "\n".join(chunks)})
            if not out.strip():
                return Result(False, f"`{' '.join(args)}` printed nothing - empty output",
                              details={"stdout": "\n".join(chunks)})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    stdout = "\n".join(chunks)
    return Result(True, "help and list ran with output", tail(stdout),
                  details={"stdout": stdout, "texts": [], "artifacts": [str(exe)]})


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    slug = _slug(d)
    exe = _exe(d, slug, build_res)
    if not exe.exists():
        return Result(False, f"nothing to install: {exe} missing (run appforge verify first)")
    dest_dir, shim = _paths(slug)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / exe.name
    shutil.copy2(exe, dest)
    try:
        import win_install  # another agent's module; optional
    except Exception:  # noqa: BLE001
        win_install = None
    if win_install and hasattr(win_install, "install_cli"):
        r = win_install.install_cli(slug, str(dest))
        if isinstance(r, Result):
            if not r.ok:
                return r
        elif not r:
            return Result(False, "win_install.install_cli reported failure")
        return Result(True, f"installed {dest} with PATH shim via win_install", artifacts=[str(dest)],
                      details={"exe": str(dest), "shim": str(shim)})
    if shim.exists() and "appforge-shim" not in shim.read_text(encoding="utf-8", errors="replace"):
        return Result(False, f"refusing to overwrite non-appforge file {shim}")
    shim.parent.mkdir(parents=True, exist_ok=True)
    shim.write_text(f'@echo off\nrem appforge-shim\n"{dest}" %*\n', encoding="utf-8")
    return Result(True, f"installed {dest}; shim {shim}", artifacts=[str(dest)],
                  details={"exe": str(dest), "shim": str(shim)})


def post_install(d: Path, opts: dict) -> Result:
    slug = _slug(Path(d))
    _, shim = _paths(slug)
    if not shim.exists():
        return Result(False, f"shim missing: {shim}")
    rc, out = run(["cmd", "/c", str(shim), "help"], cwd=Path(d), env=_genv(), timeout=60)
    if rc != 0 or "panic:" in out or not out.strip():
        return Result(False, f"installed `{slug} help` failed (rc={rc})", tail(out),
                      details={"stdout": out})
    return Result(True, f"installed `{slug} help` printed output", tail(out),
                  details={"stdout": f"$ {slug} help (rc={rc})\n{out}", "texts": [],
                           "installed": True})


def rollback(d: Path, opts: dict) -> Result:
    slug = _slug(Path(d))
    dest_dir, shim = _paths(slug)
    removed = []
    if shim.exists() and "appforge-shim" in shim.read_text(encoding="utf-8", errors="replace"):
        shim.unlink()
        removed.append(str(shim))
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
        removed.append(str(dest_dir))
    return Result(True, "rolled back: " + (", ".join(removed) if removed else "nothing to remove"))


def smells(d: Path) -> Result:
    files = [f for f in source_files(Path(d)) if f.suffix == ".go"]
    if not files:
        return Result(False, "no .go files found")
    problems = []
    has_main = False
    for f in files:
        txt = f.read_text(encoding="utf-8", errors="replace")
        if re.search(r"^func main\(\)", txt, re.M):
            has_main = True
        for word in _BANNED:
            if word in txt:
                problems.append(f"{f.name} contains placeholder text '{word}'")
    if not has_main:
        problems.append("no `func main()` found - the app has no entry point")
    if problems:
        return Result(False, "placeholder or empty app: " + "; ".join(problems),
                      "\n".join(problems))
    return Result(True, f"{len(files)} .go files, no placeholders, main present")
