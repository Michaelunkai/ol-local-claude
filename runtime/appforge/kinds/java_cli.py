"""appforge kind `java-cli`: console app in plain JDK 17. javac + jar only, offline, no Gradle/Maven.

Every function returns Result and never raises.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, count_tests_in_output,
                    tail, JAVA_HOME, ROOT)

KIND = "java-cli"
DESCRIPTION = "Console app in plain Java 17 (javac + jar, no Gradle/Maven), text-file storage, self-run tests"
LANGUAGES = ["java"]
GUIDE = """java-cli playbook (plain JDK 17, no Gradle/Maven, works offline)
Layout: src/main/java/<pkg>/Main.java = command dispatch only. Store.java = logic + file IO.
Task.java = immutable record. Tests: src/test/java/<pkg>/StoreTest.java.
Each static method named test* is one test. Write one test per user demand.
Add a command: (1) add a case in Main.run  (2) put its logic in Store  (3) add testX in StoreTest
(4) add a DEMANDS line, e.g.  - [ ] Adds milk | run: "java -jar build/<slug>.jar add milk" => "Added"
Build errors look like  File.java:LINE: error: MESSAGE. Open that file at that line, fix it, verify again.
Never leave placeholder text (TODO, Lorem, Hello World, not implemented) in the code.
Data file: APP_DATA_DIR env var if set, else %APPDATA%/<slug>/tasks.txt. Smoke tests use a temp dir.
Do not add Gradle, Maven or jars. Only javac and jar are used.
"""

MARK = "rem appforge-shim"
PLACEHOLDER_PATTERNS = [
    (r"Hello World", 0),
    (r"\bTODO\b", 0),
    (r"Lorem", 0),
    (r"not implemented", re.IGNORECASE),
]


def _java(tool: str) -> str:
    p = Path(JAVA_HOME) / "bin" / (tool + ".exe")
    return str(p) if p.exists() else tool


def _slug(d: Path) -> str:
    name = ""
    try:
        name = json.loads((Path(d) / ".appforge.json").read_text(encoding="utf-8")).get("name", "")
    except Exception:  # noqa: BLE001
        name = ""
    return names(name or Path(d).name)["__APP_SLUG__"]


def _sources(d: Path, which: str) -> list[Path]:
    base = Path(d) / "src" / which / "java"
    return sorted(p for p in base.rglob("*.java")) if base.is_dir() else []


def _pkg_of(d: Path, which: str, f: Path) -> str:
    rel = f.relative_to(Path(d) / "src" / which / "java")
    return ".".join(rel.parent.parts)


def _main_class(d: Path) -> str | None:
    for f in _sources(d, "main"):
        if f.name == "Main.java":
            pkg = _pkg_of(d, "main", f)
            return f"{pkg}.Main" if pkg else "Main"
    return None


def _jar_path(d: Path, build_res=None) -> Path:
    if build_res is not None:
        for a in getattr(build_res, "artifacts", None) or []:
            if str(a).endswith(".jar"):
                return Path(a)
    return Path(d) / "build" / f"{_slug(d)}.jar"


def _javac(d: Path, srcs: list[Path], out: Path, cp: str | None = None) -> tuple[int, str]:
    """Compile with an @argfile (avoids long command lines). Paths are relative to d, forward slashes."""
    out.mkdir(parents=True, exist_ok=True)
    argf = out.parent / f"argfile-{out.name}.txt"
    argf.write_text("\n".join('"' + p.relative_to(d).as_posix() + '"' for p in srcs), encoding="utf-8")
    cmd = [_java("javac"), "-encoding", "UTF-8", "-d", out.relative_to(d).as_posix()]
    if cp:
        cmd += ["-cp", cp]
    cmd.append("@" + argf.relative_to(d).as_posix())
    return run(cmd, cwd=d, timeout=300)


def _exercise(prefix: list[str], env: dict, cwd: Path, label: str) -> tuple[bool, str, str]:
    """Run help, add, list through prefix. Returns (ok, message, transcript)."""
    transcript = []
    for args in (["help"], ["add", "smoke check"], ["list"]):
        rc, out = run(prefix + args, cwd=cwd, env=env, timeout=60)
        transcript.append(f"$ {' '.join(args)}  (rc {rc})\n{out}")
        if rc != 0:
            return False, f"{label}: '{' '.join(args)}' exited {rc}", "\n".join(transcript)
        if "Exception in thread" in out:
            return False, f"{label}: '{' '.join(args)}' crashed with an exception", "\n".join(transcript)
        if not out.strip():
            return False, f"{label}: '{' '.join(args)}' printed nothing", "\n".join(transcript)
    return True, f"{label}: help, add, list all ran", "\n".join(transcript)


def detect(d: Path) -> int:
    d = Path(d)
    if not (d / "src" / "main" / "java").is_dir():
        return 0
    if list(d.glob("build.gradle*")) or list(d.glob("settings.gradle*")) or (d / "pom.xml").exists():
        return 0
    if (d / "src" / "main" / "AndroidManifest.xml").exists():
        return 0
    return 50


def scaffold(name: str, d: Path, opts: dict | None = None) -> Result:
    try:
        files = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
        if not files:
            return Result(False, summary="template java-cli is empty or missing")
        return Result(True, summary=f"scaffolded {len(files)} files for {names(name)['__APP_NAME__']}",
                      artifacts=files)
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"scaffold failed: {e!r}")


def build(d: Path, opts: dict | None = None) -> Result:
    try:
        d = Path(d)
        srcs = _sources(d, "main")
        if not srcs:
            return Result(False, summary="no Java sources under src/main/java")
        mainc = _main_class(d)
        if not mainc:
            return Result(False, summary="no Main.java under src/main/java; the jar needs a main class")
        slug = _slug(d)
        if (d / "build").exists():
            shutil.rmtree(d / "build")
        rc, log = _javac(d, srcs, d / "build" / "classes")
        if rc != 0:
            errors = [ln for ln in log.splitlines() if ": error:" in ln]
            first = errors[0] if errors else "see log"
            return Result(False, summary=f"javac failed with {len(errors)} error(s). First: {first}. "
                                         "Open that file at that line, fix it, then run verify again.",
                          log=tail(log))
        jar = d / "build" / f"{slug}.jar"
        rc2, log2 = run([_java("jar"), "--create", "--file", f"build/{slug}.jar",
                         "--main-class", mainc, "-C", "build/classes", "."], cwd=d, timeout=120)
        if rc2 != 0 or not jar.exists():
            return Result(False, summary="jar packaging failed", log=tail(log + log2))
        return Result(True, summary=f"built build/{slug}.jar ({jar.stat().st_size} bytes) from {len(srcs)} sources",
                      log=tail(log + log2), artifacts=[jar])
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"build crashed: {e!r}")


def test(d: Path, opts: dict | None = None) -> Result:
    try:
        d = Path(d)
        tests = _sources(d, "test")
        if not tests:
            return Result(False, summary="no test sources under src/test/java; add StoreTest-style tests",
                          details={"tests": 0})
        if not (d / "build" / "classes").is_dir():
            return Result(False, summary="build/classes missing; run build first", details={"tests": 0})
        tc = d / "build" / "test-classes"
        rc, log = _javac(d, tests, tc, cp="build/classes")
        if rc != 0:
            return Result(False, summary="test compile failed", log=tail(log), details={"tests": 0})
        cp = "build" + os.sep + "classes" + os.pathsep + "build" + os.sep + "test-classes"
        total, out_all, failed = 0, [], []
        for f in tests:
            if not f.name.endswith("Test.java"):
                continue
            fqn = (_pkg_of(d, "test", f) + "." if _pkg_of(d, "test", f) else "") + f.stem
            rc, out = run([_java("java"), "-cp", cp, fqn], cwd=d, timeout=300)
            out_all.append(f"$ java {fqn} (rc {rc})\n{out}")
            total += count_tests_in_output(out)
            if rc != 0:
                failed.append(fqn)
        log = "\n".join(out_all)
        if failed:
            return Result(False, summary=f"tests failed in: {', '.join(failed)}. Read the FAILED lines above.",
                          log=tail(log), details={"tests": total})
        if total == 0:
            return Result(False, summary="0 tests ran; the test runner must print 'N passed, 0 failed'",
                          log=tail(log), details={"tests": 0})
        return Result(True, summary=f"{total} passed, 0 failed", log=tail(log), details={"tests": total})
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"test crashed: {e!r}", details={"tests": 0})


def smoke(d: Path, opts: dict | None, build_res: Result) -> Result:
    tmp = Path(tempfile.mkdtemp(prefix="appforge-smoke-"))
    try:
        d = Path(d)
        jar = _jar_path(d, build_res)
        if not jar.exists():
            return Result(False, summary="jar missing; run build first")
        env = tool_env({"APP_DATA_DIR": str(tmp)})
        ok, msg, transcript = _exercise([_java("java"), "-jar", str(jar)], env, tmp, "smoke")
        details = {"stdout": transcript, "texts": []}
        if not ok:
            return Result(False, summary=f"{msg}. Fix the code, build, then verify again.",
                          log=tail(transcript), details=details)
        return Result(True, summary=msg, log=tail(transcript), details=details)
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"smoke crashed: {e!r}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _win_install():
    p = Path(ROOT) / "win_install.py"
    if not p.exists():
        return None
    try:
        spec = importlib.util.spec_from_file_location("af_win_install", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:  # noqa: BLE001
        return None


def _install_dir(slug: str) -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "Programs" / "AppForge" / slug


def _shim_path(slug: str) -> Path:
    return Path.home() / ".local" / "bin" / f"{slug}.cmd"


def _write_shim(shim: Path, java_exe: str, jar: Path) -> Result:
    if shim.exists() and MARK not in shim.read_text(encoding="utf-8", errors="replace"):
        return Result(False, summary=f"refusing to overwrite non-appforge file {shim}")
    shim.parent.mkdir(parents=True, exist_ok=True)
    shim.write_text(f"@echo off\n{MARK}\n\"{java_exe}\" -jar \"{jar}\" %*\n", encoding="utf-8")
    return Result(True, summary=f"shim written: {shim}", details={"shim": str(shim)})


def install(d: Path, opts: dict | None, build_res: Result) -> Result:
    try:
        d = Path(d)
        slug = _slug(d)
        jar = _jar_path(d, build_res)
        if not jar.exists():
            return Result(False, summary="no built jar; run appforge verify first")
        dest_dir = _install_dir(slug)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_jar = dest_dir / jar.name
        shutil.copy2(jar, dest_jar)
        java_exe = _java("java")
        wi = _win_install()
        if wi is not None and hasattr(wi, "install_cli"):
            r = wi.install_cli(slug, java_exe, args_prefix=f'-jar "{dest_jar}"')
            if not getattr(r, "ok", bool(r)):
                return Result(False, summary=f"win_install.install_cli failed: {getattr(r, 'summary', r)}")
        else:
            r = _write_shim(_shim_path(slug), java_exe, dest_jar)
            if not r.ok:
                return Result(False, summary=r.summary)
        return Result(True, summary=f"installed {slug} to {dest_dir}; shim {_shim_path(slug)}",
                      details={"installed_dir": str(dest_dir), "jar": str(dest_jar),
                               "shim": str(_shim_path(slug))})
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"install crashed: {e!r}")


def post_install(d: Path, opts: dict | None = None) -> Result:
    tmp = Path(tempfile.mkdtemp(prefix="appforge-post-"))
    try:
        slug = _slug(Path(d))
        shim = _shim_path(slug)
        if not shim.exists():
            return Result(False, summary=f"shim {shim} missing after install")
        env = tool_env({"APP_DATA_DIR": str(tmp)})
        ok, msg, transcript = _exercise(["cmd", "/c", str(shim)], env, tmp, "installed app")
        details = {"stdout": transcript, "texts": []}
        if not ok:
            return Result(False, summary=f"{msg}. Reinstall after fixing.", log=tail(transcript), details=details)
        return Result(True, summary=msg, log=tail(transcript), details=details)
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"post-install crashed: {e!r}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rollback(d: Path, opts: dict | None = None) -> Result:
    try:
        slug = _slug(Path(d))
        notes = []
        wi = _win_install()
        if wi is not None and hasattr(wi, "uninstall_cli"):
            try:
                wi.uninstall_cli(slug)
                notes.append("uninstall_cli called")
            except Exception as e:  # noqa: BLE001
                notes.append(f"uninstall_cli error: {e!r}")
        shim = _shim_path(slug)
        if shim.exists():
            if MARK in shim.read_text(encoding="utf-8", errors="replace"):
                shim.unlink()
                notes.append(f"removed {shim}")
            else:
                notes.append(f"kept non-appforge file {shim}")
        dest = _install_dir(slug)
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
            notes.append(f"removed {dest}")
        return Result(True, summary="; ".join(notes) or "nothing to roll back")
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"rollback crashed: {e!r}")


def smells(d: Path) -> Result:
    hits = []
    try:
        for f in _sources(Path(d), "main"):
            txt = f.read_text(encoding="utf-8", errors="replace")
            for pat, flags in PLACEHOLDER_PATTERNS:
                if re.search(pat, txt, flags):
                    hits.append(f"{f.relative_to(Path(d)).as_posix()}: contains '{pat}'")
        if not _sources(Path(d), "main"):
            hits.append("no Java sources under src/main/java")
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"smells crashed: {e!r}")
    if hits:
        return Result(False, summary="placeholder or empty code: " + "; ".join(hits[:5]) +
                      ". Replace it with real logic.")
    return Result(True, summary="no placeholder code found")
