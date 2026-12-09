"""Rust command-line app kind. GNU toolchain only (stable-x86_64-pc-windows-gnu).

Never change the toolchain, add a linker config, or pass --target here.
"""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path

from common import Result, run, tool_env, substitute_tree, names, TEMPLATES, which, tail

KIND = "rust-cli"
DESCRIPTION = "Rust command-line app (cargo, std-only starter); installs with cargo install"
LANGUAGES = ["rust"]

GUIDE = """RUST CLI PLAYBOOK (kind rust-cli)
Layout: Cargo.toml, src/lib.rs (pure logic + #[cfg(test)] unit tests), src/main.rs (args + file I/O only),
tests/cli.rs (runs the real binary). Start from `appforge new rust-cli "<Name>"`; it builds as is.
Rules:
- Std only first. Need a crate? Add it under [dependencies] in Cargo.toml; cargo downloads it on build.
- Every demand gets logic in lib.rs and a #[test] next to it. Run `cargo test --release` after each change.
- New command: add a match arm in run() in src/main.rs; add its help line in help_text() in src/lib.rs.
- Read the real compiler error: the first `error[E....]` line names the file and line. Fix that first.
- Toolchain is GNU. Do NOT run rustup default/toolchain install msvc, do NOT add .cargo/config.toml, do NOT use --target.
- No "Hello World", "TODO", "Lorem", todo!() or unimplemented!() in shipped code.
- Data file location comes from env APP_DATA_DIR (tests and smoke set it to a temp dir).
Commands: build `cargo build --release`; test `cargo test --release`; run `target/release/<app>.exe help`.
Demand examples (DEMANDS.md):
  - [ ] Help works | run: "target/release/<app>.exe help" => "(?i)usage"
  - [ ] Add task | run: "target/release/<app>.exe add milk" => "Added"
  - [ ] List shows it | out: "milk"
Install: `appforge install <dir>` runs `cargo install --path . --force` (goes to F:/backup/rust/cargo/bin).
"""

CARGO_BIN = r"F:\backup\rust\cargo\bin"


def _cargo() -> list:
    p = which("cargo") or str(Path(CARGO_BIN) / "cargo.exe")
    return [p]


def _bin_dir() -> Path:
    return Path(tool_env()["CARGO_HOME"]) / "bin"


def _slug(d: Path) -> str | None:
    try:
        txt = (Path(d) / "Cargo.toml").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r'(?ms)^\[package\].*?^name\s*=\s*"([^"]+)"', txt)
    return m.group(1) if m else None


def _exe(d: Path, slug: str) -> Path:
    return Path(d) / "target" / "release" / f"{slug}.exe"


def detect(d: Path) -> int:
    d = Path(d)
    if not (d / "Cargo.toml").exists():
        return 0
    txt = (d / "Cargo.toml").read_text(encoding="utf-8", errors="replace")
    if "[[bin]]" in txt or (d / "src" / "main.rs").exists():
        return 60
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        d = Path(d)
        d.mkdir(parents=True, exist_ok=True)
        files = substitute_tree(TEMPLATES / KIND, d, names(name))
        return Result(True, f"scaffolded {len(files)} files into {d}",
                      artifacts=[str(f) for f in files])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    slug = _slug(d)
    if not slug:
        return Result(False, "Cargo.toml has no [package] name = \"...\"; fix Cargo.toml")
    rc, out = run(_cargo() + ["build", "--release"], cwd=d, timeout=1200)
    exe = _exe(d, slug)
    if rc != 0 or not exe.exists():
        return Result(False,
                      f"cargo build --release failed (rc {rc}). Fix the first error[E....] in the log "
                      f"(file and line are shown), then rebuild.",
                      log=tail(out))
    return Result(True, f"built {exe.name}", log=tail(out), artifacts=[str(exe)])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    rc, out = run(_cargo() + ["test", "--release"], cwd=d, timeout=1200)
    passed = sum(int(n) for n in re.findall(r"test result: ok\. (\d+) passed", out))
    failed_marker = "FAILED" in out
    details = {"tests": passed}
    if rc != 0 or failed_marker:
        return Result(False, f"cargo test failed (rc {rc}). Read the FAILED test name and its panic message, fix it.",
                      log=tail(out), details=details)
    if passed == 0:
        return Result(False, "0 tests ran. Add #[test] functions in src/lib.rs and tests/cli.rs.",
                      log=tail(out), details=details)
    return Result(True, f"{passed} tests passed", log=tail(out), details=details)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    slug = _slug(d)
    exe = _exe(d, slug) if slug else None
    if not exe or not exe.exists():
        return Result(False, "built exe not found; build must pass before smoke")
    data = Path(tempfile.mkdtemp(prefix="rustcli-smoke-"))
    env = tool_env({"APP_DATA_DIR": str(data)})
    chunks = []
    ok = True
    try:
        for args in (["help"], ["add", "smoke test task"], ["list"]):
            rc, out = run([str(exe)] + args, cwd=d, timeout=60, env=env)
            chunks.append(f"$ {slug} {' '.join(args)}\n{out}")
            if rc != 0 or "panicked" in out or not out.strip():
                ok = False
                break
    finally:
        shutil_rm(data)
    stdout = "\n".join(chunks)
    if not ok:
        return Result(False, "smoke failed: non-zero exit, panic, or empty output. See stdout.",
                      log=tail(stdout), details={"stdout": stdout})
    return Result(True, "help/add/list ran with output", log=tail(stdout),
                  artifacts=[str(exe)], details={"stdout": stdout})


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    rc, out = run(_cargo() + ["install", "--path", ".", "--force"], cwd=d, timeout=1200)
    slug = _slug(d)
    target = _bin_dir() / f"{slug}.exe" if slug else None
    ok = rc == 0 and target is not None and target.exists()
    if not ok:
        return Result(False, f"cargo install failed (rc {rc}). Read the error in the log.",
                      log=tail(out), details={"installed": False})
    return Result(True, f"installed {target}", log=tail(out), artifacts=[str(target)],
                  details={"installed": True, "path": str(target)})


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    slug = _slug(d)
    exe = _bin_dir() / f"{slug}.exe" if slug else None
    if not exe or not exe.exists():
        return Result(False, f"installed exe missing at {exe}")
    rc, out = run([str(exe), "help"], cwd=d, timeout=60)
    ok = rc == 0 and bool(out.strip()) and "panicked" not in out
    return Result(ok, "installed copy ran help" if ok else f"installed copy failed (rc {rc})",
                  log=tail(out), artifacts=[str(exe)],
                  details={"stdout": out, "installed": True, "package": slug, "artifacts": [str(exe)]})


def rollback(d: Path, opts: dict) -> Result:
    slug = _slug(Path(d))
    if not slug:
        return Result(False, "no package name in Cargo.toml; nothing to uninstall")
    rc, out = run(_cargo() + ["uninstall", slug], cwd=d, timeout=300)
    return Result(rc == 0, f"cargo uninstall {slug} rc {rc}", log=tail(out))


def smells(d: Path) -> Result:
    bad = []
    patterns = [r"todo!\s*\(", r"unimplemented!\s*\(", r"Hello World", r"\bTODO\b", r"Lorem"]
    for f in Path(d).rglob("*.rs"):
        if "target" in f.relative_to(d).parts:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for p in patterns:
            if re.search(p, text):
                bad.append(f"{f.relative_to(d)}: matches {p}")
    if bad:
        return Result(False, "placeholder code found: " + "; ".join(bad[:5]))
    return Result(True, "no placeholder markers in .rs files")


def shutil_rm(p: Path) -> None:
    shutil.rmtree(p, ignore_errors=True)
