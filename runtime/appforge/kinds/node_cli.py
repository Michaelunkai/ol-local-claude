"""node-cli kind: Node.js ESM command-line app (zero deps). Install = `npm install -g .`"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path

from common import Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir, count_tests_in_output, tail, source_files, SKIP_DIRS  # noqa: F401

KIND = "node-cli"
DESCRIPTION = "Node.js ESM command-line app (bin/cli.mjs, zero deps, npm global install)"
LANGUAGES = ["javascript"]
GUIDE = """NODE-CLI PLAYBOOK (Node.js ESM CLI, zero dependencies)
Layout (created by `appforge new node-cli "<Name>"`):
  package.json        "type": "module", "bin": {"<slug>": "bin/cli.mjs"}, scripts.test = "node --test"
  bin/cli.mjs         entry point: parses args with node:util parseArgs, prints results only
  src/core.mjs        pure logic + JSON file storage (put ALL logic here)
  test/core.test.mjs  unit tests for src/core.mjs
  test/cli.test.mjs   runs bin/cli.mjs in a child process (spawnSync)
  README.md           has a "How to extend" section
Rules:
- Logic goes in src/core.mjs as pure functions; cli.mjs only parses args and prints.
- Add a command = (1) logic in core, (2) a test in test/core.test.mjs, (3) an `if (cmd === '...')`
  branch in bin/cli.mjs, (4) a line in HELP, (5) a test in test/cli.test.mjs.
- Errors: throw new Error('clear message, example: ...'); cli.mjs prints "Error: <msg>" and exits 1.
  Unknown command: print a hint and exit 2. Never print a stack trace to the user.
- Data file: honour process.env.APP_DATA_FILE (tests and verify use a temp file).
- Use only node: built-ins (node:fs, node:util, node:child_process ...). No npm dependencies.
- Every command prints a real line on success (e.g. "Added #1: milk"); `list` on empty data prints
  "No items yet..." (never empty output).
- Forbidden words anywhere: "Hello World", "TODO", "Lorem".
Test style: `import { test } from 'node:test'; import assert from 'node:assert/strict';`
Run tests: `node --test` (must print "# pass N" with N >= 4 and "# fail 0").
Demand examples (DEMANDS.md):
  - [ ] Adds an item | run: "node bin/cli.mjs add milk" => "Added"
  - [ ] Lists items | run: "node bin/cli.mjs list" => "milk"
  - [ ] Help works | run: "node bin/cli.mjs --help" => "Usage|usage"
Pitfalls: `npm install -g .` needs a `bin` entry; the global command name is the package name.
"""


def _pkg(d: Path) -> dict:
    try:
        return json.loads((Path(d) / "package.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _slug(d: Path) -> str:
    return str(_pkg(d).get("name") or Path(d).name)


def _js_files(d: Path):
    for sub in ("bin", "src"):
        base = Path(d) / sub
        if base.is_dir():
            for f in sorted(base.rglob("*")):
                if f.is_file() and f.suffix in (".mjs", ".js") and "node_modules" not in f.relative_to(d).parts:
                    yield f


def detect(d: Path) -> int:
    d = Path(d)
    pkg = _pkg(d)
    if pkg and pkg.get("bin") and not (d / "index.html").exists():
        return 50
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        files = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
        return Result(True, f"scaffolded {len(files)} files", artifacts=[str(f) for f in files])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    pkg = _pkg(d)
    if not pkg.get("bin"):
        return Result(False, "package.json has no \"bin\" entry - add one, e.g. {\"bin\": {\"<slug>\": \"bin/cli.mjs\"}}")
    out = []
    bad = 0
    files = list(_js_files(d))
    for f in files:
        rc, txt = run(["node", "--check", str(f)], cwd=d, timeout=60)
        if rc != 0:
            bad += 1
            out.append(f"SYNTAX ERROR in {f.relative_to(d)}:\n{txt}")
    if not files:
        return Result(False, "no .mjs/.js files under bin/ or src/")
    if bad:
        return Result(False, f"{bad} file(s) have syntax errors", log=tail("\n".join(out)))
    if pkg.get("dependencies"):
        rc, txt = run("npm install --no-audit --no-fund", cwd=d, timeout=300, shell=True)
        out.append(txt)
        if rc != 0:
            return Result(False, "npm install failed", log=tail(txt))
    cli = d / "bin" / "cli.mjs"
    artifacts = [str(cli)] if cli.exists() else []
    if not artifacts:
        return Result(False, "bin/cli.mjs is missing")
    return Result(True, f"checked {len(files)} JS files", log=tail("\n".join(out)), artifacts=artifacts)


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    rc, txt = run(["node", "--test", "--test-reporter=tap"], cwd=d, timeout=300)
    m_pass = re.search(r"# pass (\d+)", txt)
    m_fail = re.search(r"# fail (\d+)", txt)
    if not m_pass and not m_fail:
        m_pass = re.search(r"[ℹi] pass (\d+)", txt)
        m_fail = re.search(r"[ℹi] fail (\d+)", txt)
    passed = int(m_pass.group(1)) if m_pass else 0
    failed = int(m_fail.group(1)) if m_fail else (0 if rc == 0 else 1)
    details = {"tests": passed, "failed": failed}
    if passed == 0 or failed > 0 or rc != 0:
        return Result(False, f"tests: {passed} passed, {failed} failed (rc {rc}) - fix the failing test output below",
                      log=tail(txt), details=details)
    return Result(True, f"tests: {passed} passed, 0 failed", log=tail(txt), details=details)


def _run_bin(d: Path, cmd_prefix, args, data_file: str):
    env = tool_env({"APP_DATA_FILE": data_file})
    return run(cmd_prefix + args, cwd=d, timeout=60, env=env)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    tmp = Path(tempfile.mkdtemp(prefix="nodecli-smoke-"))
    data = str(tmp / "data.json")
    try:
        chunks, stdout_parts = [], []
        for args in (["--help"], ["add", "smoke check"], ["list"]):
            rc, txt = _run_bin(d, ["node", "bin/cli.mjs"], args, data)
            chunks.append(f"$ node bin/cli.mjs {' '.join(args)} (rc {rc})\n{txt}")
            if rc != 0:
                return Result(False, f"`node bin/cli.mjs {' '.join(args)}` exited {rc}",
                              log=tail("\n".join(chunks)), details={"stdout": "\n".join(stdout_parts)})
            if re.search(r"\n\s+at .+\(.+\)|Traceback|Error \[|ERR_", txt):
                return Result(False, f"`node bin/cli.mjs {' '.join(args)}` printed a stack trace",
                              log=tail("\n".join(chunks)), details={"stdout": "\n".join(stdout_parts)})
            if not txt.strip():
                return Result(False, f"`node bin/cli.mjs {' '.join(args)}` printed nothing - the app shows an empty result",
                              log=tail("\n".join(chunks)))
            stdout_parts.append(txt.strip())
        stdout = "\n".join(stdout_parts)
        if "smoke check" not in stdout:
            return Result(False, "`list` did not show the item that `add` created - check src/core.mjs storage",
                          log=tail("\n".join(chunks)), details={"stdout": stdout})
        return Result(True, "help, add and list ran with real output", log=tail("\n".join(chunks)),
                      details={"stdout": stdout, "texts": stdout_parts})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    rc, txt = run("npm install -g .", cwd=d, timeout=300, shell=True)
    if rc != 0:
        return Result(False, "npm install -g . failed - see log", log=tail(txt))
    return Result(True, f"installed globally: `{_slug(d)}` command", log=tail(txt))


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    slug = _slug(d)
    rc, prefix = run("npm prefix -g", cwd=d, timeout=60, shell=True)
    prefix = prefix.strip().splitlines()[-1].strip() if prefix.strip() else ""
    cmd_path = Path(prefix) / f"{slug}.cmd"
    if not prefix or not cmd_path.exists():
        # POSIX-style global bin fallback
        cmd_path = Path(prefix) / slug
    if not cmd_path.exists():
        return Result(False, f"global command not found at {cmd_path} - npm install -g did not create it")
    tmp = Path(tempfile.mkdtemp(prefix="nodecli-post-"))
    try:
        data = str(tmp / "data.json")
        env = tool_env({"APP_DATA_FILE": data})
        rc, txt = run(f'"{cmd_path}" --help', cwd=tmp, timeout=60, shell=True, env=env)
        if rc != 0 or not txt.strip() or re.search(r"\n\s+at .+\(.+\)|Traceback", txt):
            return Result(False, f"`{slug} --help` failed on the installed copy (rc {rc})", log=tail(txt),
                          details={"stdout": txt, "installed": True})
        return Result(True, f"`{slug} --help` works from the global install", log=tail(txt),
                      details={"stdout": txt, "texts": [txt.strip()], "installed": True,
                               "package": slug, "artifacts": [str(cmd_path)]})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rollback(d: Path, opts: dict) -> Result:
    slug = _slug(Path(d))
    rc, txt = run(f"npm uninstall -g {slug}", cwd=Path(d), timeout=300, shell=True)
    return Result(rc == 0, f"npm uninstall -g {slug} rc {rc}", log=tail(txt))


def smells(d: Path) -> Result:
    d = Path(d)
    bad_words = re.compile(r"Hello World|TODO|Lorem")
    hits = []
    for f in list(_js_files(d)) + [d / "README.md"]:
        if f.exists():
            txt = f.read_text(encoding="utf-8", errors="replace")
            for m in bad_words.finditer(txt):
                hits.append(f"{f.relative_to(d)}: '{m.group(0)}'")
    if hits:
        return Result(False, "placeholder text left in the app: " + "; ".join(hits[:5]),
                      log="Replace placeholder text with real code/output.")
    return Result(True, "no placeholder text")
