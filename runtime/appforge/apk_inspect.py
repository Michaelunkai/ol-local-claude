"""apk_inspect: static pre-install check for Android APKs (stdlib + Android build-tools only).

inspect(apk) -> Result. Never raises. CLI: python apk_inspect.py <apk> [--json]
exit 0 = no FAIL, exit 1 = at least one FAIL (or APK unreadable).

Catches the "app installs but shows nothing" class of bugs before the APK reaches the phone:
empty launcher UI, missing launcher, placeholder text, empty layouts, empty WebView pages.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Result, run, sdk_tool, tool_env, tail  # noqa: E402

NOWIN = 0x08000000 if os.name == "nt" else 0
DEXDUMP_TIMEOUT = 600  # seconds, wall clock for the whole dexdump pass

PLACEHOLDERS = [
    ("Hello World", re.compile(r"Hello World")),
    ("Hello Android", re.compile(r"Hello Android")),
    ("Lorem ipsum", re.compile(r"Lorem ipsum", re.I)),
    ("TODO", re.compile(r"(?<![A-Za-z0-9_])TODO(?![A-Za-z0-9_])")),
]
PRINTABLE_RUN = re.compile(rb"[\x20-\x7e]{4,}")
CONST_STR_RE = re.compile(r'const-string(?:/jumbo)? v\d+, "(.*)" // string@')
RES_STR_NAME_RE = re.compile(r"resource 0x[0-9a-f]+ string/(\S+)")
RES_STR_VALUE_RE = re.compile(r'^\s*\(\) "(.*)"\s*$')
LIB_STRING_PREFIXES = ("abc_", "mtrl_", "material_", "m3_", "design_", "androidx_", "exposed_dropdown",
                       "character_counter", "password_toggle", "bottomsheet_", "searchview_", "fab_",
                       "appbar_", "hide_bottom", "item_view_role", "icon_content", "clear_text",
                       "error_", "path_password", "status_bar_notification")
LIB_LAYOUT_PREFIXES = ("abc_", "mtrl_", "design_", "material_", "m3_", "notification_", "select_dialog_",
                       "support_simple_", "browser_actions_", "custom_dialog", "ime_", "fragment_", "test_")
# invoke line target: "Landroid/app/Activity;.setContentView:(I)V"
UI_CALL_RE = re.compile(
    r"(L[^;\s{}',]+;)\.(setContentView|setContent(?:\$default)?|loadUrl|loadData"
    r"|loadDataWithBaseURL|addContentView):\(")
INVOKE_REF_RE = re.compile(r"(L[^;\s{}',]+;)\.[^\s:,(]+:\(")
CLASS_RE = re.compile(r"Class descriptor\s*:\s*'([^']+)'")
SUPER_RE = re.compile(r"Superclass\s*:\s*'([^']+)'")
# Library classes (AndroidX, Android, Kotlin, Google SDKs...). Calls inside them never count as app UI.
# Minified app classes (R8 renames to e/g etc.) do NOT match these, so they still count as app code.
LIB_CLASS_PREFIXES = ("Landroid/", "Landroidx/", "Ljava/", "Ljavax/", "Lkotlin/", "Lkotlinx/",
                      "Lcom/google/", "Lcom/android/", "Lorg/", "Lsun/", "Lcom/squareup/",
                      "Lokhttp3/", "Lretrofit2/", "Ldagger/", "Lcom/facebook/", "Lio/",
                      "Lcom/bumptech/", "Lcom/unity3d/")


FLUTTER_ACTIVITIES = ("Lio/flutter/embedding/android/FlutterActivity;",
                      "Lio/flutter/embedding/android/FlutterFragmentActivity;")


def super_chain(classes: dict, start: str) -> list[str]:
    out, cur = [], start
    for _ in range(12):
        if not cur or cur in out or cur not in classes:
            break
        out.append(cur)
        cur = classes[cur]["super"]
    return out


def is_lib(desc: str) -> bool:
    return desc.startswith(LIB_CLASS_PREFIXES)


def _simple(desc: str) -> str:
    return desc.rsplit("/", 1)[-1].rstrip(";").replace("$", ".")


def _desc_of(binary_name: str) -> str:
    return "L" + binary_name.replace(".", "/") + ";"


# ---- dexdump streaming parse -------------------------------------------------------------
def dex_class_table(dex_path: Path, pkg: str, deadline: float):
    """Return (classes, error). classes: desc -> {"super", "ui": set, "refs": set}.
    Only the pieces needed for the UI check are kept, so memory stays small on big dex files."""
    exe = sdk_tool("dexdump")
    if not exe:
        return {}, "dexdump not found in Android build-tools"
    pkg_prefix = "L" + pkg.replace(".", "/") + "/"
    classes: dict = {}
    cur = None
    cur_is_app = False
    proc = subprocess.Popen([exe, "-d", str(dex_path)], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=tool_env(), text=True,
                            encoding="utf-8", errors="replace", creationflags=NOWIN)
    try:
        for line in proc.stdout:
            if "Class descriptor" in line:
                m = CLASS_RE.search(line)
                if m:
                    cur = classes.setdefault(m.group(1), {"super": None, "ui": set(), "refs": set()})
                    cur_is_app = not is_lib(m.group(1))
                continue
            if cur is None:
                continue
            if "Superclass" in line and cur["super"] is None:
                m = SUPER_RE.search(line)
                if m:
                    cur["super"] = m.group(1)
                continue
            if "const-string" in line and cur_is_app:
                hit = const_string_hit(line)
                if hit:
                    cur.setdefault("strings", set()).add(hit)
            if "invoke-" in line:
                for m in UI_CALL_RE.finditer(line):
                    if cur_is_app:
                        cur["ui"].add(f"{_simple(m.group(1))}.{m.group(2)}")
                for m in INVOKE_REF_RE.finditer(line):
                    if cur_is_app and not is_lib(m.group(1)):
                        cur["refs"].add(m.group(1))
            if time.monotonic() > deadline:
                proc.kill()
                return classes, f"dexdump exceeded {DEXDUMP_TIMEOUT}s"  # finally closes stdout
        proc.wait(timeout=60)
    except Exception as e:  # noqa: BLE001
        proc.kill()
        return classes, f"dexdump parse error: {e!r}"
    finally:
        proc.stdout.close()
    if proc.returncode not in (0, None) and not classes:
        return classes, f"dexdump failed rc={proc.returncode}"
    return classes, None


def resolve_launcher_ui(classes: dict, start: str, pkg: str):
    """Return (ui_calls, via, unresolved_super). UI counts ONLY when made by non-library (app) code:
    the launcher, its app superclass chain, and app helper classes it calls (depth 2).
    Library superclasses (AppCompatActivity, ComponentActivity...) are never searched."""
    cur, seen, unresolved, chain = start, set(), None, []
    for _ in range(12):
        if not cur or cur in seen:
            break
        seen.add(cur)
        if is_lib(cur):
            break  # library base class: its own setContentView does not count
        if cur not in classes:
            unresolved = cur  # app-looking class missing from the dex (e.g. a jar we cannot read)
            break
        chain.append(cur)
        if classes[cur]["ui"]:
            return sorted(classes[cur]["ui"]), _simple(cur), None
        cur = classes[cur]["super"]
    frontier = set()
    for c in chain:
        frontier |= classes[c]["refs"]
    for _ in range(2):
        nxt = set()
        for h in sorted(frontier):
            if h in seen or is_lib(h):
                continue
            seen.add(h)
            if h in classes:
                if classes[h]["ui"]:
                    return sorted(classes[h]["ui"]), _simple(h), None
                nxt |= classes[h]["refs"]
        frontier = nxt
    return [], None, unresolved


# ---- dex / resource helpers --------------------------------------------------------------
def const_string_hit(line: str):
    """Placeholder value of a dexdump const-string line, or None."""
    m = CONST_STR_RE.search(line)
    if not m:
        return None
    for _pn, rx in PLACEHOLDERS:
        if rx.search(m.group(1)):
            return m.group(1)[:120]
    return None


def is_lib_string(name: str) -> bool:
    return name.startswith(LIB_STRING_PREFIXES)


def resource_placeholder_hits(dump_text: str) -> list[str]:
    """Parse `aapt2 dump resources` text: app-own string resources (default config) holding placeholders."""
    hits, name = [], None
    for line in dump_text.splitlines():
        m = RES_STR_NAME_RE.search(line)
        if m:
            name = m.group(1)
            continue
        if name is None:
            continue
        v = RES_STR_VALUE_RE.match(line)
        if v:
            value = v.group(1)
            if not is_lib_string(name):
                for _pn, rx in PLACEHOLDERS:
                    if rx.search(value):
                        if value[:120] not in hits:
                            hits.append(value[:120])
                        break
            name = None
    return hits


def aapt_resource_placeholder_hits(aapt2: str, apk: str) -> list[str]:
    rc, out = run([aapt2, "dump", "resources", apk], timeout=600)
    return resource_placeholder_hits(out) if rc == 0 else []


def layout_state(aapt2: str, apk: str, entry: str):
    """Return True if the layout root has no child views, False if it has, None if unreadable."""
    rc, out = run([aapt2, "dump", "xmltree", apk, "--file", entry], timeout=120)
    if rc != 0:
        return None
    elems = [ln for ln in out.splitlines() if re.match(r"^\s*E: ", ln)]
    return len(elems) <= 1


def html_visible_text(raw: bytes) -> str:
    text = raw.decode("utf-8", "replace")
    m = re.search(r"<body[^>]*>(.*?)</body>", text, re.S | re.I)
    body = m.group(1) if m else text
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", body, flags=re.S | re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    return unescape(body).strip()


# ---- main entry --------------------------------------------------------------------------
def inspect(apk) -> Result:
    try:
        return _inspect(Path(apk))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"apk inspect crashed: {e!r}", log=f"crash: {e!r}")


def _inspect(apk: Path) -> Result:
    lines: list[tuple[str, str, str, str]] = []  # (status, check, message, fix)
    details: dict = {"apk": str(apk)}

    def add(status, check, msg, fix=""):
        lines.append((status, check, msg, fix))

    def finish():
        fails = [x for x in lines if x[0] == "FAIL"]
        report = []
        for status, check, msg, fix in lines:
            report.append(f"{status:<4} {check}: {msg}")
            if status in ("FAIL", "WARN") and fix:
                report.append(f"     fix: {fix}")
        if fails:
            summary = f"{len(fails)} problem(s): {fails[0][2]}"
        else:
            summary = "APK looks non-empty (static checks passed)"
        details["report"] = report
        return Result(not fails, summary, log="\n".join(report), artifacts=[str(apk)],
                      details=details)

    # 1. zip + structure
    if not apk.exists():
        add("FAIL", "zip", f"file not found: {apk}", "Pass the path of a built .apk file.")
        return finish()
    size = apk.stat().st_size
    details["apk_bytes"] = size
    if size < 2048:
        add("FAIL", "zip", f"APK is only {size} bytes", "The build produced an empty file; rebuild.")
        return finish()
    try:
        zf = zipfile.ZipFile(apk)
    except zipfile.BadZipFile:
        add("FAIL", "zip", "not a valid zip/APK file",
            "Rebuild the APK with the Android build; do not hand-copy or truncate it.")
        return finish()
    with zf:
        names = zf.namelist()
        dex_names = sorted(n for n in names if re.fullmatch(r"classes\d*\.dex", n))
        missing = [n for n in ("AndroidManifest.xml", "resources.arsc") if n not in names]
        if "AndroidManifest.xml" in missing:
            add("FAIL", "zip", "no AndroidManifest.xml inside the APK",
                "The APK is not a real Android package; check the packaging step.")
        if not dex_names:
            add("FAIL", "zip", "no classes.dex inside the APK (no compiled code)",
                "Compile the app (gradle assembleRelease) and package the dex files.")
        if missing and "resources.arsc" in missing:
            add("WARN", "zip", "no resources.arsc (app has no compiled resources)",
                "Fine only for code-only apps; otherwise the resource step failed.")
        dex_blobs = [zf.read(n) for n in dex_names]
        details["dex_bytes"] = sum(len(b) for b in dex_blobs)
        if dex_names:
            add("PASS", "zip", f"valid APK, {len(dex_names)} dex, {details['dex_bytes']} dex bytes")
        if details["dex_bytes"] < 1024 and dex_names:
            add("FAIL", "zip", "dex files are tiny (<1 KB): almost no code",
                "The app has no real code; implement the screens and rebuild.")
        assets_html = [n for n in names if re.fullmatch(r"assets/(?:.+/)?[^/]+\.html?", n, re.I)]
        layouts = [n for n in names if re.fullmatch(r"res/layout[^/]*/[^/]+\.xml", n)]
        details["layouts"] = layouts
        details["assets_html"] = assets_html

        # 7. WebView assets must have visible body text
        for n in assets_html:
            txt = html_visible_text(zf.read(n))
            if not txt and re.search(r"<script", zf.read(n).decode("utf-8", "replace"), re.I):
                add("WARN", "webview-html", f"{n} has no static text in <body> but runs a <script>: "
                    "JS-rendered page; the on-phone screen check will prove it",
                    "Also put a static heading in <body> so the page is never blank before JS runs.")
            elif not txt:
                add("FAIL", "webview-html", f"{n} has no visible text in <body>",
                    "Put real text in the page <body> (a static heading or message), "
                    "not only an empty <div id=root> filled by JS; then rebuild.")
            else:
                add("PASS", "webview-html", f"{n} has {len(txt)} chars of visible text")

    aapt2 = sdk_tool("aapt2")
    if not aapt2:
        add("FAIL", "badging", "aapt2 not found in Android build-tools",
            "Install Android build-tools 36.0.0 (ANDROID_HOME/build-tools).")
        return finish()

    # 2. badging
    rc, out = run([aapt2, "dump", "badging", str(apk)], timeout=300)
    if rc != 0:
        add("FAIL", "badging", f"aapt2 cannot read the APK: {out.strip().splitlines()[0][:200] if out.strip() else rc}",
            "Rebuild the APK; the manifest or packaging is broken.")
        return finish()
    pkg = re.search(r"^package: name='([^']+)'", out, re.M)
    pkg = pkg.group(1) if pkg else None
    details["package"] = pkg
    if not pkg:
        add("FAIL", "badging", "package name missing from manifest",
            "Set package/applicationId in the manifest and build.gradle.")
    else:
        vc = re.search(r"versionCode='([^']*)'", out)
        add("PASS", "package", f"{pkg} versionCode={vc.group(1) if vc else '?'}")
    label = re.search(r"^application-label:'([^']*)'", out, re.M)
    details["label"] = label.group(1) if label else None
    if not label or not label.group(1).strip():
        add("WARN", "label", "application-label is empty",
            "Set android:label on <application> so the launcher shows a name.")
    min_sdk = re.search(r"^minSdkVersion:'(\d+)'", out, re.M)
    tgt_sdk = re.search(r"^targetSdkVersion:'(\d+)'", out, re.M)
    details["min_sdk"] = int(min_sdk.group(1)) if min_sdk else None
    details["target_sdk"] = int(tgt_sdk.group(1)) if tgt_sdk else None
    if tgt_sdk is None:
        add("WARN", "sdk", "targetSdkVersion not set",
            "Set targetSdkVersion (Play requires a recent one).")
    else:
        add("PASS", "sdk", f"minSdk={details['min_sdk']} targetSdk={details['target_sdk']}")
    launch = re.search(r"^launchable-activity: name='([^']*)'", out, re.M)
    if not launch:
        add("FAIL", "launcher", "no launcher activity: add MAIN/LAUNCHER intent-filter",
            "In AndroidManifest.xml add <intent-filter> with action MAIN and category LAUNCHER to the activity.")
        return finish()
    launcher = launch.group(1)
    if launcher.startswith("."):
        launcher = (pkg or "") + launcher
    details["launcher"] = launcher
    add("PASS", "launcher", f"launchable activity {launcher}")

    # 5. layouts (empty root)
    empty_layouts = []
    app_layouts = [e for e in layouts if not Path(e).name.startswith(LIB_LAYOUT_PREFIXES)]
    for entry in app_layouts[:30]:
        st = layout_state(aapt2, str(apk), entry)
        if st is True:
            empty_layouts.append(entry)
    details["layouts"] = layouts
    if empty_layouts:
        add("FAIL", "layouts", f"layout has no views: {', '.join(empty_layouts)}",
            "Add the real views (TextView, Button, ...) inside the layout root.")
    elif layouts:
        add("PASS", "layouts", f"{len(layouts)} layout(s) with views")

    # 3 + 4. launcher class in dex and its UI calls
    flutter_done = False
    table_name = _desc_of(launcher)
    dex_text_exists = any(table_name.encode("ascii") in b for b in dex_blobs)
    if not dex_text_exists:
        add("FAIL", "launcher-class", f"launcher class {launcher} is not in classes.dex",
            "Fix the activity name in AndroidManifest.xml or add the class to the sources.")
        ui_calls, via, unresolved = [], None, None
        details["ui_calls"] = []
        classes = {}
        flutter_done = False
    else:
        add("PASS", "launcher-class", f"{launcher} present in dex")
        tmp = tempfile.mkdtemp(prefix="apkinsp_")
        try:
            deadline = time.monotonic() + DEXDUMP_TIMEOUT
            classes: dict = {}
            err = None
            with zipfile.ZipFile(apk) as zf2:
                for n in dex_names:
                    p = Path(tmp) / n
                    p.write_bytes(zf2.read(n))
                    part, e = dex_class_table(p, pkg or "", deadline)
                    if e:
                        err = e
                    for k, v in part.items():  # merge classes across dex files
                        if k in classes:
                            classes[k]["ui"] |= v["ui"]
                            classes[k]["refs"] |= v["refs"]
                            classes[k]["super"] = classes[k]["super"] or v["super"]
                            classes[k].setdefault("strings", set()).update(v.get("strings", set()))
                        else:
                            classes[k] = v
            if err and not classes:
                add("WARN", "ui", f"could not read bytecode: {err}",
                    "Run `aapt2`/`dexdump` manually; UI check skipped.")
                ui_calls, via, unresolved = [], None, "dexdump-error"
            else:
                if err:
                    add("WARN", "ui", f"bytecode scan partial: {err}", "")
                ui_calls, via, unresolved = resolve_launcher_ui(classes, table_name, pkg or "")
            details["ui_calls"] = ui_calls
            # Flutter: the UI is drawn by libflutter.so from Dart code, so app-code UI calls never exist
            flutter = any(re.fullmatch(r"lib/[^/]+/libflutter\.so", n) for n in names)
            if flutter and any(c in FLUTTER_ACTIVITIES for c in super_chain(classes, table_name)):
                flutter_done = True
                has_app = any(re.fullmatch(r"lib/[^/]+/libapp\.so", n) for n in names) or                     any(n.startswith("assets/flutter_assets/") and n.endswith("kernel_blob.bin") for n in names)
                if has_app:
                    add("PASS", "ui", "Flutter app: UI rendered by the Flutter engine (Dart code packaged)")
                else:
                    add("FAIL", "ui", "Flutter build has no app code (no libapp.so / flutter_assets kernel)",
                        "Run `flutter build apk` again; the Dart code was not packaged into the APK.")
        finally:
            for n in dex_names:
                try:
                    (Path(tmp) / n).unlink()
                except OSError:
                    pass
            try:
                os.rmdir(tmp)
            except OSError:
                pass

        if flutter_done:
            pass
        elif ui_calls:
            add("PASS", "ui", f"launcher sets UI via {via}: {', '.join(ui_calls[:4])}")
        elif unresolved and unresolved != "dexdump-error":
            add("WARN", "ui", f"cannot prove UI: superclass {unresolved} is not in the dex",
                "Call setContentView(...) or setContent { ... } in MainActivity.onCreate yourself.")
        elif unresolved is None:
            add("FAIL", "ui", f"MainActivity never sets any UI -> the app would show an empty screen",
                "In MainActivity.onCreate call setContentView(R.layout.<screen>) "
                "(or Compose setContent { ... }) or a WebView loadUrl/loadDataWithBaseURL.")

    # 6. placeholders: app-own dex const-strings (app package classes) + app-own string resources
    ph_hits = []
    for desc, info in classes.items():
        if not is_lib(desc):
            ph_hits.extend(sorted(info.get("strings", set())))
    ph_hits += aapt_resource_placeholder_hits(aapt2, str(apk))
    ph_hits = list(dict.fromkeys(ph_hits))
    details["placeholder_hits"] = ph_hits
    if ph_hits:
        add("FAIL", "placeholders", "placeholder text in app: " + "; ".join(repr(h) for h in ph_hits[:5]),
            "Replace the placeholder text with real app content and rebuild.")
    else:
        add("PASS", "placeholders", "no placeholder text in app code or app strings")

    return finish()


def _cli(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: python apk_inspect.py <apk> [--json]")
        return 1
    as_json = "--json" in argv
    paths = [a for a in argv if a != "--json"]
    res = inspect(paths[0])
    if as_json:
        print(json.dumps(res.to_dict(), indent=1, default=str))
    else:
        print(res.log)
        print(f"\nRESULT: {'PASS' if res.ok else 'FAIL'} - {res.summary}")
        d = res.details
        print(f"details: package={d.get('package')} label={d.get('label')!r} launcher={d.get('launcher')} "
              f"min_sdk={d.get('min_sdk')} target_sdk={d.get('target_sdk')} dex_bytes={d.get('dex_bytes')} "
              f"ui_calls={d.get('ui_calls')} layouts={len(d.get('layouts') or [])} "
              f"placeholder_hits={d.get('placeholder_hits')}")
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
