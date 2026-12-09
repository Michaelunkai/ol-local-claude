"""flutter-app kind: Flutter (Material 3) app for Android (APK) and Windows (exe). Dart code in lib/src."""
from __future__ import annotations

import importlib
import json
import os
import re
import shutil
import tempfile
import traceback
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir, tail,
                    )

KIND = "flutter-app"
DESCRIPTION = "Flutter (Material 3) app: Android APK + optional Windows exe, unit + widget tests"
LANGUAGES = ["dart"]
GUIDE = """FLUTTER-APP PLAYBOOK (Dart, Material 3, Android + Windows)
Layout: lib/main.dart (runApp only), lib/src/app.dart (MaterialApp + screens), lib/src/item_store.dart
  (pure logic, no Flutter imports), test/item_store_test.dart (unit), test/widget_test.dart (widget).
1. Every user demand needs VISIBLE text: a Text(...) widget with that exact words on a screen.
   A screen without Text = an empty app = FAIL. The AppBar title is kAppTitle.
2. Logic in lib/src/ classes; cover it with `test()` cases (>= 2 real asserts). Widget tests use
   find.text('...') for every visible string the user asked for.
3. New screen: StatelessWidget/StatefulWidget in lib/src/, open it with
   Navigator.of(context).push(MaterialPageRoute(builder: (_) => MyScreen())).
4. Packages: add under dependencies in pubspec.yaml (flutter pub add <name>). Keep the flutter_lints dev dep.
5. Build/test by hand: flutter test ; flutter build apk --debug (paths below). Use the appforge commands:
   appforge verify <dir> (build + tests + smoke + demands), then appforge install <dir>.
   Never run flutter run or adb install yourself.
6. Errors: "Because ... depends on" = fix pubspec version; "The name 'X' isn't defined" = missing import
   (package:<app>/src/...); "Gradle build failed" = read the first error line, usually SDK or JDK.
7. Never leave 'Hello World', TODO or Lorem text. Name the app with __APP_NAME__ only once in kAppTitle."""

FLUTTER_BAT = Path(os.environ.get("AF_FLUTTER_BAT") or
                   r"F:\backup\windowsapps\installed\flutter\bin\flutter.bat")
VSWHERE = Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
APK_REL = Path("build/app/outputs/flutter-apk/app-debug.apk")
WIN_DIR_REL = Path("build/windows/x64/runner/Debug")
BAD_WORDS = ["Hello World", "TODO", "Lorem"]
_TOKENS_NEED_ESCAPE = {"__APP_NAME__"}


def _win_mod():
    try:
        return importlib.import_module("win_install")
    except Exception:  # noqa: BLE001
        return None


def _dev_mod():
    try:
        return importlib.import_module("android_device")
    except Exception:  # noqa: BLE001
        return None


def _inspect_mod():
    try:
        return importlib.import_module("apk_inspect")
    except Exception:  # noqa: BLE001
        return None


def _flutter(args, cwd, timeout=1500):
    if not FLUTTER_BAT.exists():
        return 127, f"flutter.bat missing at {FLUTTER_BAT} - install the Flutter SDK there"
    return run(["cmd", "/c", str(FLUTTER_BAT), *args], cwd=cwd, timeout=timeout)


def _has_windows_toolchain() -> bool:
    if not VSWHERE.exists():
        return False
    rc, out = run([str(VSWHERE), "-products", "*", "-requires",
                   "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                   "-property", "installationPath"], timeout=60)
    return rc == 0 and bool(out.strip())


def _ident(d: Path) -> str:
    try:
        m = re.search(r"^name:\s*(\S+)", (Path(d) / "pubspec.yaml").read_text(encoding="utf-8"), re.M)
        return m.group(1) if m else Path(d).name
    except OSError:
        return Path(d).name


def _target(opts: dict, build_res) -> str:
    if opts.get("target") in ("android", "windows"):
        return opts["target"]
    arts = [str(a) for a in (getattr(build_res, "artifacts", None) or [])]
    # Windows first when an exe was built: appforge install passes no target, and the phone
    # must never be the default install target for this kind.
    if any(a.endswith(".exe") for a in arts):
        return "windows"
    if any(a.endswith(".apk") for a in arts):
        return "android"
    return "windows"


def _package(d: Path) -> str | None:
    p = Path(d) / "android" / "app" / "build.gradle"
    if not p.exists():
        p = Path(d) / "android" / "app" / "build.gradle.kts"
    if p.exists():
        m = re.search(r"applicationId\s*[=(]?\s*[\"']([\w.]+)[\"']", p.read_text(encoding="utf-8", errors="replace"))
        if m:
            return m.group(1)
    return None


def _json_safe(obj):
    return json.loads(json.dumps(obj, default=str))


def detect(d: Path) -> int:
    return 80 if (Path(d) / "pubspec.yaml").exists() else 0


def _dart_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("'", "\\'")


def _fix_dart_tokens(d: Path, mapping: dict):
    # common.substitute_tree does not treat .dart as text; replace tokens here.
    # __APP_NAME__ is a Dart string literal, so it is escaped.
    for f in Path(d).rglob("*.dart"):
        txt = f.read_text(encoding="utf-8")
        for k, v in mapping.items():
            txt = txt.replace(k, _dart_escape(v) if k in _TOKENS_NEED_ESCAPE else v)
        f.write_text(txt, encoding="utf-8", newline="")


_MSVC_RT_MARK = "CMP0091 NEW"
_MSVC_RT_LINES = (
    "# Use /MD (Release) and /MDd (Debug) explicitly. With the OLD CMP0091 default\n"
    "# the VS generator emitted no runtime and cl linked static libcpmtd with _DEBUG.\n"
    "cmake_policy(SET CMP0091 NEW)\n"
    "set(CMAKE_MSVC_RUNTIME_LIBRARY \"MultiThreaded$<$<CONFIG:Debug>:Debug>DLL\")\n"
)


def _fix_windows_runtime(d: Path) -> None:
    """Idempotently add the MSVC runtime fix right after cmake_minimum_required in windows/CMakeLists.txt."""
    cm = Path(d) / "windows" / "CMakeLists.txt"
    if not cm.exists():
        return
    txt = cm.read_text(encoding="utf-8")
    if _MSVC_RT_MARK in txt:
        return
    lines = txt.splitlines(keepends=True)
    for i, ln in enumerate(lines):
        if ln.strip().lower().startswith("cmake_minimum_required("):
            lines.insert(i + 1, _MSVC_RT_LINES)
            cm.write_text("".join(lines), encoding="utf-8")
            return


def scaffold(name: str, d: Path, opts: dict) -> Result:
    d = Path(d)
    try:
        mapping = names(name)
        written = substitute_tree(TEMPLATES / KIND, d, mapping)
        _fix_dart_tokens(d, mapping)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(traceback.format_exc()))
    # Platform folders (android/, windows/) come from the official generator; written to a temp dir
    # and copied in so existing template files (pubspec.yaml, lib/, test/) are never overwritten.
    tmp = Path(tempfile.mkdtemp(prefix="af-flutter-"))
    try:
        rc, out = _flutter(["create", "--project-name", mapping["__APP_IDENT__"], "--org", "com.appforge",
                            "--platforms", "android,windows", str(tmp / "gen")], cwd=tmp, timeout=900)
        gen = tmp / "gen"
        if rc != 0 or not (gen / "pubspec.yaml").exists():
            return Result(False, "flutter create (platform folders) failed", tail(out))
        for sub in ("android", "windows"):
            if (gen / sub).exists():
                shutil.copytree(gen / sub, d / sub, dirs_exist_ok=True)
        _fix_windows_runtime(d)
        # Generator TODO comments (applicationId, CMake) are placeholders the shared smell scan flags.
        for f in list((d / "android").rglob("*")) + list((d / "windows").rglob("*")) if (d / "android").exists() else []:
            if f.is_file() and f.suffix.lower() in (".gradle", ".kts", ".txt", ".cmake", ".xml", ".properties"):
                t = f.read_text(encoding="utf-8", errors="replace")
                kept = [ln for ln in t.splitlines(keepends=True) if "TODO" not in ln]
                if len(kept) != len(t.splitlines(keepends=True)):
                    f.write_text("".join(kept), encoding="utf-8")
        if (gen / ".metadata").exists() and not (d / ".metadata").exists():
            shutil.copy2(gen / ".metadata", d / ".metadata")
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold platform step failed: {e!r}", tail(traceback.format_exc()))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return Result(True, f"scaffolded {len(written)} template files + android/windows runners (flutter-app)",
                  artifacts=[str(d / "pubspec.yaml"), str(d / "lib" / "main.dart")])


def smells(d: Path) -> Result:
    d = Path(d)
    problems = []
    main = d / "lib" / "main.dart"
    if not main.exists():
        problems.append("lib/main.dart missing")
    elif "runApp(" not in main.read_text(encoding="utf-8", errors="replace"):
        problems.append("lib/main.dart must call runApp(...)")
    texts = 0
    for f in list((d / "lib").rglob("*.dart")) if (d / "lib").exists() else []:
        t = f.read_text(encoding="utf-8", errors="replace")
        texts += len(re.findall(r"\bText\(", t))
        for w in BAD_WORDS:
            if w in t:
                problems.append(f"{f.relative_to(d).as_posix()} contains placeholder text '{w}'")
    if texts == 0:
        problems.append("no Text(...) widgets in lib/ - the screen would be empty")
    if problems:
        return Result(False, f"{len(problems)} empty-app/placeholder problem(s)",
                      "\n".join(f"- {p}" for p in problems))
    return Result(True, "no empty-app or placeholder smells")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    if not (d / "pubspec.yaml").exists():
        return Result(False, "pubspec.yaml missing - run appforge new flutter-app first")
    rc, out = _flutter(["pub", "get"], cwd=d, timeout=900)
    if rc != 0:
        # Retry once: a concurrent flutter run can leave a stale lock in .dart_tool.
        (d / ".dart_tool" / "package_config.json").unlink(missing_ok=True)
        rc, out2 = _flutter(["pub", "get"], cwd=d, timeout=900)
        out = out + "\n--- retry ---\n" + out2
        if rc != 0:
            return Result(False, f"flutter pub get failed twice (rc {rc}) - check network or a stale lock", tail(out))
    rc, out = _flutter(["build", "apk", "--debug"], cwd=d)
    apk = d / APK_REL
    if rc != 0 or not apk.exists():
        return Result(False, f"flutter build apk --debug failed (rc {rc})", tail(out))
    artifacts = [str(apk)]
    notes = "built APK"
    if _has_windows_toolchain():
        _fix_windows_runtime(d)
        rcw, outw = _flutter(["build", "windows", "--debug"], cwd=d)
        exe = d / WIN_DIR_REL / f"{_ident(d)}.exe"
        if rcw == 0 and exe.exists():
            artifacts.append(str(exe))
            notes += " + Windows exe"
        else:
            notes += f" (Windows build failed, rc {rcw}: see log)"
            out += "\n--- flutter build windows ---\n" + tail(outw, 2000)
    else:
        notes += " (Windows skipped: Visual Studio C++ workload not installed)"
    return Result(True, notes, tail(out), artifacts=artifacts)


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    rc, out = _flutter(["test", "--reporter", "compact"], cwd=d)
    lines = [ln for ln in out.splitlines() if "All tests passed" in ln or "Some tests failed" in ln]
    m = re.search(r"\+(\d+)", lines[-1]) if lines else None
    n = int(m.group(1)) if m else 0
    if rc != 0 or any("Some tests failed" in ln for ln in lines):
        return Result(False, f"flutter test failed (rc {rc})", tail(out), details={"tests": n})
    if n == 0:
        return Result(False, "0 tests ran - add tests in test/ (unit + widget)", tail(out), details={"tests": 0})
    if n < 3:
        return Result(False, f"only {n} tests ran; need >= 3", tail(out), details={"tests": n})
    return Result(True, f"{n} flutter tests passed", tail(out), details={"tests": n})


def _widget_texts(d: Path, ev: Path) -> tuple[list[str], str]:
    out_file = ev / "widget-texts.json"
    out_file.unlink(missing_ok=True)
    rc, out = run(["cmd", "/c", str(FLUTTER_BAT), "test", "test/widget_test.dart",
                   "--plain-name", "appforge dumps visible screen texts"],
                  cwd=d, timeout=900, env=tool_env({"APPFORGE_TEXTS": str(out_file)}))
    if rc != 0 or not out_file.exists():
        return [], f"widget text dump failed (rc {rc})\n" + tail(out, 2000)
    try:
        return [str(t) for t in json.loads(out_file.read_text(encoding="utf-8"))], tail(out, 1500)
    except (OSError, ValueError) as e:
        return [], f"widget text dump unreadable: {e!r}"


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    ev = evidence_dir(d)
    arts = [str(a) for a in (build_res.artifacts or [])]
    apk = next((Path(a) for a in arts if a.endswith(".apk")), d / APK_REL)
    if not apk.exists():
        return Result(False, "no APK to smoke-test - build first")
    ins = _inspect_mod()
    if ins and hasattr(ins, "inspect"):
        r = ins.inspect(apk)
        # Flutter draws the UI with libflutter.so inside FlutterActivity, so apk_inspect's
        # "Activity sets no UI" check does not apply. The real screen is checked by the widget texts below.
        flutter_render = False
        try:
            import zipfile
            with zipfile.ZipFile(apk) as z:
                flutter_render = any(n.endswith("libflutter.so") for n in z.namelist())
        except Exception:  # noqa: BLE001
            flutter_render = False
        only_ui = not r.ok and "never sets any UI" in (r.summary or "") and flutter_render
        if not r.ok and not only_ui:
            return Result(False, f"APK inspection failed: {r.summary}", r.log)
    texts, log = _widget_texts(d, ev)
    content = [t for t in texts if t.strip() and t.strip() not in ("1",)]
    det = {"stdout": "", "texts": texts, "package": _package(d), "artifacts": arts,
           "window_via": "flutter-widget-test"}
    if len(texts) < 2:
        return Result(False, f"screen shows only {len(texts)} text(s); needs >= 2 (empty app)", log, details=det)
    if not content:
        return Result(False, "screen has no real text", log, details=det)
    return Result(True, f"APK ok + {len(texts)} visible texts from the real screen", log, details=det)


def install(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    arts = [str(a) for a in (build_res.artifacts or [])]
    target = _target(opts, build_res)
    opts["target"] = target
    if target == "windows":
        exe = next((Path(a) for a in arts if a.endswith(".exe")), d / WIN_DIR_REL / f"{_ident(d)}.exe")
        if not exe.exists():
            return Result(False, "no Windows exe - build with flutter build windows first")
        win = _win_mod()
        if win is None:
            return Result(False, "win_install module missing")
        r = win.install_app(_app_name(d), exe.parent, exe.name, KIND)
        inst = (getattr(r, "details", None) or {}).get("install_dir")
        if r.ok and inst:
            opts["install_dir"] = inst
            (evidence_dir(d) / "install-dir.json").write_text(json.dumps({"install_dir": inst}), encoding="utf-8")
        return r
    apk = next((Path(a) for a in arts if a.endswith(".apk")), d / APK_REL)
    if not apk.exists():
        return Result(False, "no APK to install - run appforge verify first")
    dev = _dev_mod()
    if dev is None:
        return Result(False, "android_device module missing")
    r = dev.install_and_check(str(apk), opts.get("serial"), package=_package(d))
    try:
        (evidence_dir(d) / "android-install.json").write_text(
            json.dumps(_json_safe(r.details or {}), indent=1), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return r


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    if opts.get("target", "android") == "windows":
        inst = opts.get("install_dir")
        p = evidence_dir(d) / "install-dir.json"
        if not inst and p.exists():
            inst = (json.loads(p.read_text(encoding="utf-8")) or {}).get("install_dir")
        if not inst:
            return Result(False, "no install_dir recorded - install step did not report one")
        exe = Path(inst) / f"{_ident(d)}.exe"
        win = _win_mod()
        if not exe.exists() or win is None:
            return Result(False, f"installed exe missing or win_install unavailable: {exe}")
        # post_install must launch the exe: gui_texts only attaches to an already-running
        # window, and nothing starts the installed app, so it always read 0 texts.
        sm = win.smoke_gui(str(exe), wait=20)
        texts = (getattr(sm, "details", None) or {}).get("texts") or []
        det = {"stdout": "", "texts": list(texts or []), "app": str(exe)}
        if len(det["texts"]) < 2:
            return Result(False, f"installed window shows only {len(det['texts'])} text(s)", details=det)
        return Result(True, f"installed window up with {len(det['texts'])} texts", details=det)
    dev = _dev_mod()
    if dev is None:
        return Result(False, "android_device module missing")
    pkg = _package(d)
    if not pkg:
        return Result(False, "applicationId not found in android/app/build.gradle")
    return dev.launch_and_read(opts.get("serial"), pkg)


def rollback(d: Path, opts: dict) -> Result:
    d = Path(d)
    if opts.get("target", "android") == "windows":
        win = _win_mod()
        if win is None:
            return Result(False, "win_install module missing")
        return win.rollback_app(_app_name(d))
    dev = _dev_mod()
    if dev is None:
        return Result(False, "android_device module missing")
    saved = {}
    try:
        saved = json.loads((evidence_dir(d) / "android-install.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        saved = {}
    return dev.rollback(saved, opts.get("serial"))


def _app_name(d: Path) -> str:
    try:
        return json.loads((Path(d) / ".appforge.json").read_text(encoding="utf-8")).get("name") or Path(d).name
    except Exception:  # noqa: BLE001
        return Path(d).name
