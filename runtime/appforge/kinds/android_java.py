"""android-java kind: pure Java Android app (XML layouts, AppCompat + Material, no Kotlin)."""
from __future__ import annotations

import importlib
import json
import re
import shutil
import zipfile
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,
                    count_tests_in_output, tail, ANDROID_HOME)

KIND = "android-java"
DESCRIPTION = "Pure Java Android app (XML layouts, AppCompat + Material, JUnit4 tests), built with Gradle"
LANGUAGES = ["java"]
GUIDE = """ANDROID-JAVA PLAYBOOK (pure Java, no Kotlin)
Layout: app/src/main/java/<pkg path>/MainActivity.java (screen logic), ItemStore.java (pure logic),
  res/layout/activity_main.xml (screen), res/values/strings.xml (text), AndroidManifest.xml (Activities),
  app/src/test/java/<pkg path>/*Test.java (JUnit4 tests). Package = applicationId in app/build.gradle.
1. Every user demand needs VISIBLE text on screen: add a TextView/Button/ListView with that text in
   activity_main.xml (or a new layout). An Activity with no visible text = an empty app = FAIL.
2. Activity must call setContentView(R.layout.<layout>) in onCreate. Find views with findViewById(R.id.x)
   and give every view an android:id="@+id/x".
3. Put text in res/values/strings.xml and use android:text="@string/x" (escape & as &amp; in XML).
4. Keep logic in plain Java classes (no android.* imports) and cover them with JUnit4 tests in
   app/src/test/java. Need >= 2 tests. Use org.junit.Test and org.junit.Assert.*.
5. New screen: new XxxActivity extends AppCompatActivity + layout + <activity android:name=".XxxActivity"/>
   in AndroidManifest.xml. Start it with startActivity(new Intent(this, XxxActivity.class)).
6. Add a library: one line in app/build.gradle dependencies (use versions already cached or standard ones).
7. Gradle errors: "Could not resolve" = check the version string; "resource not found" = missing
   strings/layout id; "cannot find symbol R.id.x" = the id is not in the layout XML.
8. Build + test: cd into the project, run gradlew.bat assembleDebug testDebugUnitTest --console=plain
   (appforge verify does this). Then: appforge verify <dir>, then appforge install <dir>.
   Never run raw adb install yourself."""

GRADLE_TASKS = ["assembleDebug", "testDebugUnitTest", "--console=plain"]
APK_REL = Path("app/build/outputs/apk/debug/app-debug.apk")
TEST_RES = Path("app/build/test-results")
BAD_WORDS = ["Hello World", "TODO", "Lorem"]


def _android_module():
    try:
        return importlib.import_module("android_device")
    except Exception:  # noqa: BLE001
        return None


def _inspect_module():
    try:
        return importlib.import_module("apk_inspect")
    except Exception:  # noqa: BLE001
        return None


def _package(d: Path) -> str | None:
    for rel in ("app/build.gradle", "app/build.gradle.kts"):
        p = Path(d) / rel
        if p.exists():
            m = re.search(r"applicationId\s*[=(]?\s*[\"']([\w.]+)[\"']", p.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1)
    return None


def _apk(d: Path, build_res: Result | None = None) -> Path | None:
    if build_res and build_res.artifacts:
        p = Path(str(build_res.artifacts[0]))
        if p.exists():
            return p
    p = Path(d) / APK_REL
    return p if p.exists() else None


def _json_safe(obj):
    return json.loads(json.dumps(obj, default=str))


def detect(d: Path) -> int:
    d = Path(d)
    if not ((d / "settings.gradle").exists() or (d / "settings.gradle.kts").exists()):
        return 0
    src = d / "app" / "src"
    if not (d / "app" / "src" / "main" / "java").exists():
        return 0
    if not any((d / "app" / "src" / "main" / "java").rglob("*.java")):
        return 0
    if src.exists() and any(src.rglob("*.kt")):
        return 0
    return 55


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        d = Path(d)
        files = substitute_tree(TEMPLATES / KIND, d, names(name))
        # gradlew.bat must keep CRLF line endings (substitute_tree rewrites text as LF).
        shutil.copy2(TEMPLATES / KIND / "gradlew.bat", d / "gradlew.bat")
        sdk = str(ANDROID_HOME).replace("\\", "/")
        (d / "local.properties").write_text(f"sdk.dir={sdk}\n", encoding="utf-8")
        return Result(True, f"scaffolded {len(files) + 1} files for {names(name)['__APP_PKG__']}",
                      artifacts=[str(d / "settings.gradle"), str(d / "app" / "build.gradle")])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(str(e)))


def smells(d: Path) -> Result:
    d = Path(d)
    app = d / "app" / "src"
    problems = []
    main_act = list((d / "app" / "src" / "main" / "java").rglob("MainActivity.java"))
    if not main_act:
        problems.append("no MainActivity.java under app/src/main/java")
    else:
        txt = main_act[0].read_text(encoding="utf-8", errors="replace")
        if "setContentView" not in txt:
            problems.append(f"{main_act[0].name}: onCreate must call setContentView(R.layout.<layout>)")
    layouts = list((app / "main" / "res" / "layout").glob("*.xml")) if (app / "main" / "res" / "layout").exists() else []
    visible = 0
    for lf in layouts:
        t = lf.read_text(encoding="utf-8", errors="replace")
        visible += len(re.findall(r"<(TextView|Button|ListView|RecyclerView|EditText)\b", t))
    if visible == 0:
        problems.append("no visible views (TextView/Button/ListView) in res/layout - the screen would be empty")
    if app.exists():
        for kf in app.rglob("*.kt"):
            problems.append(f"Kotlin source found ({kf.name}); this kind is pure Java")
        for f in list(app.rglob("*.java")) + list(app.rglob("*.xml")):
            t = f.read_text(encoding="utf-8", errors="replace")
            for w in BAD_WORDS:
                if w in t:
                    problems.append(f"{f.relative_to(d).as_posix()} contains placeholder text '{w}'")
    if problems:
        return Result(False, f"{len(problems)} empty-app/placeholder problem(s)",
                      "\n".join(f"- {p}" for p in problems))
    return Result(True, "no empty-app or placeholder smells")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    if not (d / "gradlew.bat").exists():
        return Result(False, "gradlew.bat missing - run appforge new android-java first")
    # absolute path: cmd does not resolve a bare gradlew.bat from cwd here
    rc, out = run(["cmd", "/c", str((d / "gradlew.bat").resolve()), *GRADLE_TASKS], cwd=d, timeout=1500)
    if rc != 0:
        return Result(False, f"gradle assembleDebug/testDebugUnitTest failed (rc {rc})", tail(out))
    apk = d / APK_REL
    if not apk.exists():
        return Result(False, f"build finished but {APK_REL.as_posix()} is missing", tail(out))
    return Result(True, f"built {apk.name}", tail(out), artifacts=[str(apk)])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    xmls = list((d / TEST_RES).rglob("*.xml")) if (d / TEST_RES).exists() else []
    total = failed = 0
    for x in xmls:
        t = x.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"<testsuite\b[^>]*\btests=\"(\d+)\"", t)
        if m:
            total += int(m.group(1))
        for attr in ("failures", "errors"):
            m2 = re.search(rf"<testsuite\b[^>]*\b{attr}=\"(\d+)\"", t)
            if m2:
                failed += int(m2.group(1))
    if total == 0:
        return Result(False, "0 unit tests ran - add JUnit4 tests in app/src/test/java (need >= 2)",
                      "Looked in app/build/test-results/**/*.xml. Run gradlew.bat testDebugUnitTest.",
                      details={"tests": 0})
    if failed:
        return Result(False, f"{failed} unit test failure(s) out of {total}",
                      details={"tests": total, "failed": failed})
    if total < 2:
        return Result(False, f"only {total} unit test ran; need >= 2", details={"tests": total})
    return Result(True, f"{total} unit tests passed", details={"tests": total, "failed": 0})


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    apk = _apk(d, build_res)
    if not apk:
        return Result(False, "no APK to smoke-test")
    pkg = _package(d)
    ins = _inspect_module()
    if ins and hasattr(ins, "inspect"):
        r = ins.inspect(apk)
        if not r.ok:
            return Result(False, f"APK inspection failed: {r.summary}", r.log)
    else:
        try:
            with zipfile.ZipFile(apk) as z:
                names_in = set(z.namelist())
        except Exception as e:  # noqa: BLE001
            return Result(False, f"APK is not a valid zip: {e!r}")
        missing = [n for n in ("AndroidManifest.xml", "classes.dex") if n not in names_in]
        if missing:
            return Result(False, f"APK missing {', '.join(missing)}")
    return Result(True, f"APK structure ok ({apk.name})",
                  details={"texts": [], "package": pkg, "stdout": "", "artifacts": [str(apk)]})


def install(d: Path, opts: dict, build_res: Result) -> Result:
    dev = _android_module()
    if dev is None:
        return Result(False, "android_device module missing")
    apk = _apk(Path(d), build_res)
    if not apk:
        return Result(False, "no APK to install - run appforge verify first")
    r = dev.install_and_check(str(apk), opts.get("serial"), package=_package(Path(d)))
    try:
        ev = evidence_dir(Path(d)) / "android-install.json"
        ev.write_text(json.dumps(_json_safe(r.details or {}), indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return r


def post_install(d: Path, opts: dict) -> Result:
    dev = _android_module()
    if dev is None:
        return Result(False, "android_device module missing")
    pkg = _package(Path(d))
    if not pkg:
        return Result(False, "applicationId not found in app/build.gradle")
    return dev.launch_and_read(opts.get("serial"), pkg)


def rollback(d: Path, opts: dict) -> Result:
    dev = _android_module()
    if dev is None:
        return Result(False, "android_device module missing")
    saved = {}
    p = Path(d) / ".appforge" / "evidence" / "android-install.json"
    try:
        saved = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        saved = {}
    return dev.rollback(saved, opts.get("serial"))
