"""kind android-compose: Kotlin + Jetpack Compose (Material 3) Android app. Offline-first Gradle build."""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir, tail,
                    SKIP_DIRS, ANDROID_HOME)

KIND = "android-compose"
DESCRIPTION = "Android app in Kotlin + Jetpack Compose (Material 3), builds offline, JUnit tests, installs on phone"
LANGUAGES = ["kotlin"]
GUIDE = """ANDROID COMPOSE PLAYBOOK (kind android-compose)
Layout (after `appforge new`):
- app/src/main/java/<pkg>/AppState.kt  : PURE Kotlin logic. Every action = fun returning a NEW AppState.
- app/src/main/java/<pkg>/MainScreen.kt: the Compose UI. Keep it dumb: read state, call AppState functions.
- app/src/main/java/<pkg>/MainActivity.kt: entry point. Do not put UI logic here.
- app/src/test/java/<pkg>/*Test.kt     : JUnit4 tests for AppState (run on the JVM).
- app/build.gradle.kts                : dependencies, applicationId (package), minSdk 26, targetSdk 36.

Add a feature:
1. Add data + a fun in AppState.kt (returns AppState). Add a unit test in AppStateTest.kt.
2. Add a Button/Text in MainScreen.kt that calls it: state = state.yourFun().
3. Give buttons and important texts Modifier.testTag("...") so the UI can be checked.

EVERY demand needs VISIBLE TEXT on screen: a Text("...") that says it. An empty screen fails verify.
No "Hello World", "TODO", "Lorem" text anywhere (verify rejects it).
Add a new dependency: put it in app/build.gradle.kts dependencies {} with a real version.
Compose versions come from the BOM line `compose-bom:2026.11.01`; do NOT pin material3/ui yourself.

Build (offline-first, uses cached Gradle + Android SDK):
  gradlew.bat assembleDebug testDebugUnitTest --console=plain   (run inside the project folder)
Common errors and fixes:
- "SDK location not found": local.properties must have sdk.dir=<ANDROID_HOME path>. appforge writes it.
- "Unresolved reference" in Compose: add the import (e.g. androidx.compose.material3.Text).
- "Could not resolve ..." with no network: check the version exists in the Gradle cache; keep the template versions.
- Test count 0: a test class must be in app/src/test/java and have @Test methods, class public.
- Java/JDK errors: JAVA_HOME is set by appforge; do not change global env.
Then: appforge verify <folder>; FAIL -> read the report, fix, verify again. PASS -> appforge install <folder>.
"""
PLACEHOLDER_RE = re.compile(r"Hello World|TODO|Lorem", re.IGNORECASE)
APK_REL = Path("app") / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"


def _gradle_files(d: Path):
    for f in Path(d).rglob("build.gradle*"):
        if not any(p in SKIP_DIRS for p in f.relative_to(d).parts[:-1]):
            yield f


def detect(d: Path) -> int:
    d = Path(d)
    if not (d / "settings.gradle.kts").exists() and not (d / "settings.gradle").exists():
        return 0
    for f in _gradle_files(d):
        try:
            if "compose" in f.read_text(encoding="utf-8", errors="replace").lower():
                return 60
        except OSError:
            continue
    return 0


def _ptr(d: Path) -> str:
    """Escape a Windows path for local.properties (forward slashes, colon escaped)."""
    return str(ANDROID_HOME).replace("\\", "/").replace(":", "\\:")


def scaffold(name: str, d: Path, opts: dict) -> Result:
    src = TEMPLATES / KIND
    if not src.exists():
        return Result(False, f"template missing: {src}")
    d = Path(d)
    files = substitute_tree(src, d, names(name))
    (d / "local.properties").write_text(f"sdk.dir={_ptr(d)}\n", encoding="utf-8")
    return Result(True, f"scaffolded {len(files)} files for '{name}' in {d}",
                  artifacts=[str(x) for x in files])


def _pkg(d: Path) -> str | None:
    for f in (d / "app" / "build.gradle.kts", d / "app" / "build.gradle"):
        if f.exists():
            m = re.search(r'applicationId\s*=?\s*"([^"]+)"', f.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1)
    return None


def _apk(d: Path) -> Path:
    return Path(d) / APK_REL


def smells(d: Path) -> Result:
    """Catch placeholder text and screens with no Compose UI."""
    d = Path(d)
    src = d / "app" / "src"
    if not src.exists():
        return Result(False, "no app/src folder - not an android-compose project")
    bad, has_ui = [], False
    for f in src.rglob("*.kt"):
        txt = f.read_text(encoding="utf-8", errors="replace")
        for m in PLACEHOLDER_RE.finditer(txt):
            bad.append(f"{f.relative_to(d)}: placeholder '{m.group(0)}'")
        if "@Composable" in txt:
            has_ui = True
    if not has_ui:
        bad.append("no @Composable function in app/src: the app would show an empty screen")
    if bad:
        return Result(False, f"{len(bad)} smell(s)", "\n".join(bad[:30]))
    return Result(True, "no placeholders, Compose UI present")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    gw = d / "gradlew.bat"
    if not gw.exists():
        return Result(False, "gradlew.bat missing - rerun appforge new or copy the wrapper")
    rc, out = run(["cmd", "/c", str(gw.resolve()), "assembleDebug", "testDebugUnitTest", "--console=plain"],
                  cwd=d, timeout=1500, env=tool_env())
    apk = _apk(d)
    if rc != 0:
        return Result(False, f"gradle failed (rc {rc})", tail(out))
    if not apk.exists():
        return Result(False, f"build ok but APK missing: {APK_REL}", tail(out))
    return Result(True, f"built {apk.name}", tail(out), artifacts=[str(apk)])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    total = failed = 0
    for xml in d.glob("app/build/test-results/**/*.xml"):
        try:
            for suite in ET.parse(xml).getroot().iter("testsuite"):
                t = int(suite.get("tests", "0"))
                bad = int(suite.get("failures", "0")) + int(suite.get("errors", "0"))
                total += t
                failed += bad
        except (ET.ParseError, ValueError):
            failed += 1
    if total == 0:
        return Result(False, "0 unit tests ran - add JUnit tests in app/src/test/java", details={"tests": 0})
    if failed:
        return Result(False, f"{failed} of {total} unit tests failed (see app/build/reports/tests)",
                      details={"tests": total, "failed": failed})
    return Result(True, f"{total} unit tests passed", details={"tests": total})


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    apk = Path(build_res.artifacts[0]) if build_res.artifacts else _apk(d)
    pkg = _pkg(d)
    if not apk.exists():
        return Result(False, f"APK not found: {apk}")
    ai = None
    try:
        import apk_inspect  # noqa: F401
        ai = apk_inspect
    except Exception:  # noqa: BLE001
        ai = None
    if ai is not None and hasattr(ai, "inspect"):
        try:
            r = ai.inspect(apk)
        except Exception as e:  # noqa: BLE001
            r = Result(False, f"apk_inspect crashed: {e!r}")
        # apk_inspect scans the whole APK, so it also sees AndroidX library code: empty library
        # layouts (notification templates) and library strings like "TODO". The app's own source
        # is checked by smells() (placeholders) and the UI by demands. Ignore only these two
        # checks here; every other apk_inspect FAIL still fails the stage.
        fails = [ln for ln in (r.log or "").splitlines() if ln.startswith("FAIL ")]
        lib_noise = ("FAIL layouts:", "FAIL placeholders:")
        if not r.ok and fails and all(ln.startswith(lib_noise) for ln in fails):
            r = Result(True, "APK ok (ignored apk_inspect library-only false positives: layouts, placeholders)",
                       r.log, r.artifacts, r.details)
        r.details = dict(r.details or {}, texts=[], package=pkg)
        return r
    try:
        with zipfile.ZipFile(apk) as z:
            names_in = set(z.namelist())
    except zipfile.BadZipFile:
        return Result(False, "APK is not a valid zip")
    missing = [n for n in ("AndroidManifest.xml", "classes.dex", "resources.arsc") if n not in names_in]
    if missing:
        return Result(False, f"APK missing {', '.join(missing)}")
    return Result(True, "APK structure ok (apk_inspect not available)",
                  details={"texts": [], "package": pkg, "artifacts": [str(apk)]})


def _evidence_file(d: Path) -> Path:
    return evidence_dir(d) / "android-install.json"


def _android_device():
    try:
        import android_device
        return android_device
    except Exception:  # noqa: BLE001
        return None


def install(d: Path, opts: dict, build_res: Result) -> Result:
    dev = _android_device()
    if dev is None or not hasattr(dev, "install_and_check"):
        return Result(False, "android_device module missing")
    d = Path(d)
    apk = Path(build_res.artifacts[0]) if build_res.artifacts else _apk(d)
    pkg = _pkg(d)
    try:
        r = dev.install_and_check(str(apk), opts.get("serial"), package=pkg)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install_and_check crashed: {e!r}")
    safe = {k: v for k, v in (r.details or {}).items() if isinstance(v, (str, int, float, bool, list, type(None)))}
    safe["package"] = pkg
    safe["serial"] = opts.get("serial")
    _evidence_file(d).write_text(json.dumps(safe, indent=1, default=str), encoding="utf-8")
    return r


def post_install(d: Path, opts: dict) -> Result:
    dev = _android_device()
    if dev is None or not hasattr(dev, "launch_and_read"):
        return Result(False, "android_device.launch_and_read missing")
    pkg = _pkg(Path(d))
    try:
        return dev.launch_and_read(opts.get("serial"), pkg)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"launch_and_read crashed: {e!r}")


def rollback(d: Path, opts: dict) -> Result:
    dev = _android_device()
    p = _evidence_file(Path(d))
    saved = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    if dev is None or not hasattr(dev, "rollback"):
        return Result(True, "no android_device.rollback; nothing to undo")
    try:
        return dev.rollback(saved, opts.get("serial"))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"rollback crashed: {e!r}")
