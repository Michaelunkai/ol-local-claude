"""appforge polish - professional-quality ADVICE for any app kind. Never fails.

check(d, kind=None) -> Result. ok is ALWAYS True. Advice only: smells.py owns hard failures.
log lines: "ADVICE [area] file:line - what to improve - how". Score = 100 - weighted advice (floor 0).
Families: android, web, desktop, cli (by kind name and by files) plus general checks for every app.
Never raises. Regex/xml based, stdlib only. Build/vendor dirs are skipped via common.source_files.
"""
from __future__ import annotations

import re
import traceback
from pathlib import Path

from common import Result, source_files, tail

MAX_BYTES = 1_000_000
TEST_DIR_RE = re.compile(r"(^|/)(tests?|__tests__|spec|specs|androidtest)(/|$)", re.I)
TEST_FILE_RE = re.compile(r"(^test_|_test\.|tests?\.(kt|java|cs)$|\.(test|spec)\.[cm]?[jt]sx?$)", re.I)
TEST_COUNT_RE = re.compile(r"\bdef test_|@Test\b|\[Fact\]|\[Test\]|#\[test\]|\bfunc Test\w*\(|"
                           r"\b(?:it|test)\(\s*['\"`]|\bdescribe\(")
SECRET_RE = re.compile(r"(?i)(api[_-]?key|secret|token|passwd|password|access[_-]?key)\s*[:=]\s*"
                       r"['\"][A-Za-z0-9_\-/+]{16,}['\"]|\bAKIA[0-9A-Z]{16}\b|\bsk-[A-Za-z0-9]{20,}\b|"
                       r"\bghp_[A-Za-z0-9]{30,}\b")
PKG_LABEL_RE = re.compile(r"^[a-z0-9_]+(\.[a-z0-9_]+)+$")


def _is_test(rel: str) -> bool:
    return bool(TEST_DIR_RE.search(rel)) or bool(TEST_FILE_RE.search(rel.split("/")[-1]))


def _ln(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _find_ln(text: str, rx: str, flags: int = 0) -> int:
    m = re.search(rx, text, flags)
    return _ln(text, m.start()) if m else 1


def _add(out: list, area: str, rel: str, line: int, what: str, how: str, weight: int) -> None:
    out.append((area, rel, line, what, how, weight))


def _load(d: Path) -> list:
    """(rel, suffix, text, is_test) for every readable source file."""
    files = []
    for f in source_files(d):
        try:
            if f.stat().st_size > MAX_BYTES:
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = f.relative_to(d).as_posix()
        files.append((rel, f.suffix.lower(), text, _is_test(rel)))
    return files


def _families(kind: str, files: list) -> set:
    k = (kind or "").lower()
    fam = set()
    texts = "\n".join(t for _, _, t, _ in files)
    if re.search(r"\bandroid\b", k) or any(r.lower().endswith("androidmanifest.xml") for r, *_ in files):
        fam.add("android")
    if re.search(r"\b(web|html|site)\b", k) or any(s in (".html", ".htm") for _, s, _, _ in files):
        fam.add("web")
    if re.search(r"\b(desktop|gui|winforms|wpf|tk|tkinter|electron|window)\b", k) or \
            re.search(r"import tkinter|System\.Windows\.Forms|PyQt|PySide|BrowserWindow", texts):
        fam.add("desktop")
    if re.search(r"\b(cli|console|command)\b", k) or re.search(r"\bargparse\b|import click|System\.CommandLine", texts):
        fam.add("cli")
    return fam


# ---- family checks ---------------------------------------------------------------------------

def _android(d: Path, files: list, out: list) -> None:
    src = [f for f in files if not f[3]]
    manifest = next((f for f in src if f[0].lower().endswith("androidmanifest.xml")), None)
    mtext = manifest[2] if manifest else ""
    strings = "\n".join(t for r, _, t, _ in src if r.endswith("values/strings.xml"))
    themes = [(r, t) for r, _, t, _ in src if re.search(r"values/(themes|styles)\.xml$", r)]
    th_text = "\n".join(t for _, t in themes)
    gradle = [(r, t) for r, _, t, _ in src if r.endswith(("build.gradle", "build.gradle.kts"))]
    kt = [(r, t) for r, s, t, _ in src if s in (".kt", ".java")]
    kt_text = "\n".join(t for _, t in kt)
    layouts = [(r, t) for r, s, t, _ in src if s == ".xml" and "res/layout" in r]

    if manifest:
        if "android:icon=" not in mtext:
            _add(out, "icon", manifest[0], _find_ln(mtext, r"<application"),
                 "no app icon set in manifest", 'add android:icon="@mipmap/ic_launcher" to <application>', 8)
        if not any("ic_launcher" in f[0] for f in files):
            _add(out, "icon", "res", 1, "no ic_launcher icon files",
                 "add res/mipmap-anydpi-v26/ic_launcher.xml (adaptive icon) and mipmap PNGs", 6)
        m = re.search(r'android:label="([^"]*)"', mtext)
        label = None
        if m and m.group(1).startswith("@string/"):
            sm = re.search(r'<string\s+name="%s"[^>]*>([^<]*)</string>' % re.escape(m.group(1)[8:]), strings)
            label = sm.group(1) if sm else None
        elif m:
            label = m.group(1)
        if not label or not label.strip() or PKG_LABEL_RE.match(label.strip()):
            _add(out, "name", manifest[0], _find_ln(mtext, r"android:label"),
                 "app label missing or shows the package id",
                 'set <string name="app_name">My App</string> with a human-readable name', 5)
        if 'supportsRtl="true"' not in mtext:
            _add(out, "rtl", manifest[0], _find_ln(mtext, r"<application"),
                 "RTL not supported", 'add android:supportsRtl="true" to <application>', 2)

    for r, t in gradle:
        if "defaultConfig" in t and "versionName" not in t:
            _add(out, "version", r, _find_ln(t, r"defaultConfig"), "no versionName",
                 'add versionName "1.0" inside defaultConfig', 3)

    if themes and "Material" not in th_text:
        _add(out, "theme", themes[0][0], 1, "no Material theme parent",
             "use parent=\"Theme.Material3.DayNight.NoActionBar\" for a modern look", 5)
    if kt and "setContent" in kt_text and "MaterialTheme" not in kt_text:
        _add(out, "theme", kt[0][0], _find_ln(kt[0][1], r"setContent"),
             "Compose screen not wrapped in MaterialTheme",
             "wrap setContent content in MaterialTheme { ... } (Material3)", 5)
    if (themes or kt) and "DayNight" not in th_text and "values-night" not in "\n".join(f[0] for f in files) \
            and "isSystemInDarkTheme" not in kt_text:
        _add(out, "dark", (themes or kt)[0][0], 1, "no dark theme",
             "add res/values-night/themes.xml or use isSystemInDarkTheme() in Compose", 4)

    for r, t in kt:
        if re.search(r"\bText\(\s*\"[^\"$]*[A-Za-z]", t):
            n = len(re.findall(r"\bText\(\s*\"[^\"$]*[A-Za-z][^\"]*\"", t))
            _add(out, "strings", r, _find_ln(t, r"\bText\(\s*\""),
                 f"{n} hardcoded UI string(s) in Text(...)",
                 'move them to res/values/strings.xml and use stringResource(R.string.x)', min(n, 4))
        lines = t.splitlines()
        missing = 0
        first = 0
        for i, ln in enumerate(lines):
            if re.search(r"\b(Icon|Image)\(", ln):
                window = " ".join(lines[i:i + 4])
                if "contentDescription" not in window:
                    missing += 1
                    first = first or i + 1
        if missing:
            _add(out, "a11y", r, first, f"{missing} Icon/Image without contentDescription",
                 'pass contentDescription = "what it shows" (or null only for pure decoration)', min(missing, 3))
        for i, ln in enumerate(lines):
            if re.search(r"size\((\d+)\.dp\)", ln):
                size = int(re.search(r"size\((\d+)\.dp\)", ln).group(1))
                window = " ".join(lines[i:i + 3])
                if size < 48 and re.search(r"clickable|IconButton|Button", window):
                    _add(out, "touch", r, i + 1, f"tap target {size}dp is under 48dp",
                         "make the clickable area at least 48.dp (Modifier.sizeIn(minWidth=48.dp, minHeight=48.dp))", 3)
                    break
        if re.search(r"\b(OutlinedTextField|TextField|EditText)\(", t) and \
                not re.search(r"isError|error|validat|required|isBlank|trim\(|KeyboardType|inputType", t, re.I):
            _add(out, "validation", r, _find_ln(t, r"TextField|EditText"), "input field has no validation",
                 "check input (isBlank / format) and show isError + supportingText", 3)
        if re.search(r"\bLazyColumn\(|RecyclerView|ListView|\bitems\(", t) and \
                not re.search(r"(?i)empty|nothing|no \w+ (yet|found|to show)|no items", t):
            _add(out, "empty", r, _find_ln(t, r"LazyColumn|RecyclerView|ListView|items\("),
                 "list has no empty state", 'show a message like "No items yet" when the list is empty', 4)

    for r, t in layouts:
        for tag in re.findall(r"<ImageView\b[^>]*>", t):
            if "contentDescription" not in tag:
                _add(out, "a11y", r, _find_ln(t, re.escape(tag)), "ImageView without android:contentDescription",
                     'add android:contentDescription="@string/..." (or "@null" if decorative)', 1)
                break
        for tag in re.findall(r"<(?:Button|ImageButton)\b[^>]*>", t):
            hm = re.search(r'layout_height="(\d+)dp"', tag)
            if hm and int(hm.group(1)) < 48:
                _add(out, "touch", r, _find_ln(t, re.escape(tag)), f"button height {hm.group(1)}dp under 48dp",
                     'set android:minHeight="48dp" on the button', 3)
                break
        for m in re.finditer(r'android:text="([^"@][^"]*)"', t):
            if re.search(r"[A-Za-z]", m.group(1)):
                _add(out, "strings", r, _ln(t, m.start()), "hardcoded android:text",
                     'use android:text="@string/..." and put the text in strings.xml', 1)
                break
        root = re.search(r"<(\w[\w.]*)\b([^>]*)>", t)
        if root and root.group(1) in ("LinearLayout", "ConstraintLayout", "FrameLayout", "ScrollView") and \
                not re.search(r"padding|layout_margin", root.group(2)):
            _add(out, "layout", r, _ln(t, root.start()), "root layout has no padding or margin",
                 'add android:padding="16dp" to the root view', 2)


def _web(d: Path, files: list, out: list) -> None:
    src = [f for f in files if not f[3]]
    html = [(r, t) for r, s, t, _ in src if s in (".html", ".htm")]
    css = "\n".join(t for _, s, t, _ in src if s == ".css")
    alltext = "\n".join(t for _, s, t, _ in src if s in (".html", ".htm", ".css", ".js", ".ts", ".jsx", ".tsx"))
    js = [(r, t) for r, s, t, _ in src if s in (".js", ".ts", ".jsx", ".tsx", ".mjs")]
    for r, t in html:
        if not re.search(r"<meta[^>]*name=[\"']viewport", t, re.I):
            _add(out, "responsive", r, 1, "no viewport meta tag",
                 '<meta name="viewport" content="width=device-width, initial-scale=1">', 8)
        if re.search(r"<html(?![^>]*\blang=)[^>]*>", t, re.I):
            _add(out, "a11y", r, _find_ln(t, r"<html", re.I), "<html> has no lang attribute",
                 '<html lang="en"> (use the real language)', 5)
        if not re.search(r"<title>\s*[^<\s][^<]*</title>", t, re.I):
            _add(out, "title", r, 1, "missing or empty <title>", "add <title>App Name</title>", 6)
        imgs = [m for m in re.finditer(r"<img\b[^>]*>", t, re.I) if "alt=" not in m.group(0).lower()]
        if imgs:
            _add(out, "a11y", r, _ln(t, imgs[0].start()), f"{len(imgs)} <img> without alt",
                 'add alt="short description" (alt="" for decorative images)', min(len(imgs), 4))
        labels_for = set(re.findall(r"<label[^>]*\bfor=[\"']([^\"']+)", t, re.I))
        missing = 0
        first = 0
        for m in re.finditer(r"<(input|select|textarea)\b([^>]*)>", t, re.I):
            attrs = m.group(2)
            if re.search(r"type=[\"']?(hidden|submit|button|reset|image)", attrs, re.I):
                continue
            if "aria-label" in attrs or "aria-labelledby" in attrs:
                continue
            idm = re.search(r"\bid=[\"']([^\"']+)", attrs)
            if idm and idm.group(1) in labels_for:
                continue
            missing += 1
            first = first or _ln(t, m.start())
        if missing:
            _add(out, "a11y", r, first, f"{missing} form control(s) without a label",
                 "add a <label for=id> or aria-label to each input", min(missing, 3))
        empties = [m for m in re.finditer(r"<button\b(?![^>]*aria-label)[^>]*>\s*</button>", t, re.I)]
        if empties:
            _add(out, "a11y", r, _ln(t, empties[0].start()), f"{len(empties)} empty <button> without label",
                 "give the button text or an aria-label", min(len(empties), 3))
        if re.search(r"<(ul|table)\b|\.map\(|innerHTML", t + "\n".join(x[1] for x in js)) and \
                not re.search(r"(?i)empty|no \w+ yet|nothing", t):
            _add(out, "empty", r, 1, "list or table has no empty state text",
                 'show "No items yet" when the data is empty', 2)
    if css or html:
        if re.search(r"outline\s*:\s*(none|0)\b", css + "\n".join(t for _, t in html)) and \
                not re.search(r":focus-visible|:focus\b", css):
            _add(out, "a11y", "styles.css", 1, "focus outline removed with no replacement",
                 "keep a visible :focus-visible style (e.g. outline: 2px solid)", 3)
        if "prefers-color-scheme" not in css + "".join(t for _, t in html):
            _add(out, "theme", (html[0][0] if html else "styles.css"), 1, "no dark mode (prefers-color-scheme)",
                 "add @media (prefers-color-scheme: dark) { ... } color overrides", 2)
        if "@media" not in css and not re.search(r"\b(flex|grid)\b", css + "".join(t for _, t in html)):
            _add(out, "responsive", (html[0][0] if html else "styles.css"), 1, "layout is not responsive",
                 "use flex/grid and @media (max-width: 600px) rules", 4)
    if html and not re.search(r"rel=[\"'](shortcut\s+)?icon", "".join(t for _, t in html)) and \
            not any(re.search(r"favicon|\.ico$", f[0], re.I) for f in files):
        _add(out, "icon", html[0][0], 1, "no favicon", '<link rel="icon" href="favicon.svg">', 2)
    logs = sum(len(re.findall(r"console\.log\(", t)) for _, s, t, _ in src
               if s in (".js", ".ts", ".jsx", ".tsx", ".mjs", ".html"))
    if logs > 3:
        _add(out, "polish", "app", 1, f"{logs} console.log calls left in the code",
             "remove debug logging or use console.error only for real failures", 2)


def _desktop(d: Path, files: list, out: list) -> None:
    src = [f for f in files if not f[3]]
    text = "\n".join(t for _, _, t, _ in src)
    first = next((r for r, s, _, _ in src if s in (".py", ".cs", ".js", ".ts", ".kt", ".java", ".xaml")), "app")
    if not re.search(r"\.title\(|\.Text\s*=\s*\"|\btitle\s*[:=]|Title=|setWindowTitle|window\.title|<title>", text):
        _add(out, "window", first, 1, "window has no real title",
             'set a title like "Task Manager" (tk: root.title(...), WinForms: Text = "...")', 4)
    if not re.search(r"minsize\(|MinimumSize|minWidth|minimumSize|setMinimumSize|minimumWidth", text):
        _add(out, "window", first, 1, "no minimum window size",
             "set a minimum size so layouts never collapse (root.minsize(480, 360))", 2)
    has_buttons = re.search(r"Button|button|<button|QPushButton", text)
    if has_buttons and not re.search(r"<Return>|Keys\.Enter|keydown|Key\.Enter|KeyPress|KeyDown|ShortcutKey|Ctrl|Control", text):
        _add(out, "keyboard", first, 1, "no keyboard shortcut or Enter-to-submit",
             'bind <Return> / Keys.Enter / Ctrl+S to the main action', 3)
    if not re.search(r"padx|pady|Padding|padding|margin|Margin|spacing|gap", text):
        _add(out, "layout", first, 1, "no padding around widgets",
             "add padx/pady (tk), Padding (WinForms) or spacing in the layout", 3)
    if not re.search(r"(?i)messagebox|showinfo|showerror|StatusStrip|StatusLabel|statusbar|status_label|snack|toast|QMessageBox|setStatus|status", text):
        _add(out, "feedback", first, 1, "no status or feedback after actions",
             "show a status line or message box after save/add/delete", 3)
    if not re.search(r"iconbitmap|iconphoto|ApplicationIcon|<ApplicationIcon|\.ico\b|icon\s*:", text):
        _add(out, "icon", first, 1, "app has no window icon", "set an icon (tk iconphoto, .csproj ApplicationIcon)", 2)
    if re.search(r"(?i)\b(delete|remove|erase)\w*\b", text) and \
            not re.search(r"(?i)askyesno|askokcancel|YesNo|OKCancel|confirm|QMessageBox\.question|are you sure", text):
        _add(out, "confirm", first, 1, "destructive delete has no confirmation",
             "ask 'Are you sure?' (messagebox.askyesno / MessageBox YesNo) before deleting", 4)
    if re.search(r"Listbox|ListView|DataGridView|QListWidget|TreeView", text) and \
            not re.search(r"(?i)empty|no items|nothing", text):
        _add(out, "empty", first, 1, "list widget has no empty state",
             'show "No items yet" text when the list is empty', 2)


def _cli(d: Path, files: list, out: list) -> None:
    src = [f for f in files if not f[3]]
    text = "\n".join(t for _, _, t, _ in src)
    first = next((r for r, s, _, _ in src if s in (".py", ".go", ".js", ".ts", ".cs", ".rs", ".java", ".kt")), "app")
    framework = re.search(r"argparse|click|typer|commander|System\.CommandLine|cobra|clap", text)
    if not re.search(r"--version|\.version\(|version\s*=|\"-V\"|\bversion\b", text):
        _add(out, "cli", first, 1, "no --version flag", "add --version (argparse: action='version')", 4)
    if not framework and not re.search(r"--help|\busage\b|-h\b", text, re.I):
        _add(out, "cli", first, 1, "no --help", "add --help text with usage and examples", 6)
    if not re.search(r"sys\.exit\(|exit\(|os\.Exit\(|process\.exit\(|Environment\.Exit|System\.exit|ExitCode|"
                     r"std::process::exit|parser\.error\(|SystemExit|return [1-9]\b", text):
        _add(out, "cli", first, 1, "no non-zero exit code on errors",
             "exit with code 1 on failure (sys.exit(1)) so scripts can detect it", 4)
    for r, _, t, _ in src:
        m = re.search(r"print\(\s*f?[\"'][^\"'\n]*(error|Error|failed|Failed)", t)
        if m and not re.search(r"stderr|eprint|console\.error|Console\.Error|os\.Stderr|std::cerr|System\.err|file=sys", t):
            _add(out, "cli", r, _ln(t, m.start()), "error message printed to stdout",
                 "write errors to stderr (print(..., file=sys.stderr))", 2)
            break
    if not re.search(r"[Ee]xamples?\b|epilog|usage:\s", text):
        _add(out, "cli", first, 1, "help text has no examples", "add an Examples: block to --help", 2)


def _general(d: Path, files: list, out: list) -> None:
    readme = d / "README.md"
    if not readme.exists():
        _add(out, "docs", "README.md", 1, "no README.md", "write README.md with a Usage section", 5)
    else:
        rt = readme.read_text(encoding="utf-8", errors="replace")
        if not re.search(r"^#+\s*usage\b", rt, re.I | re.M):
            _add(out, "docs", "README.md", 1, "README has no Usage section",
                 "add '## Usage' with the exact command(s) to run the app", 3)
    if not (d / ".gitignore").exists():
        _add(out, "repo", ".gitignore", 1, "no .gitignore", "add .gitignore (build/, __pycache__/, .env)", 2)
    demands = 0
    dm = d / "DEMANDS.md"
    if dm.exists():
        demands = len(re.findall(r"(?m)^\s*-\s*\[[ xX]\]", dm.read_text(encoding="utf-8", errors="replace")))
    tests = 0
    for rel, _, t, is_t in files:
        if is_t:
            tests += len(TEST_COUNT_RE.findall(t))
    if demands and tests < demands:
        _add(out, "tests", "tests", 1, f"{tests} test(s) for {demands} demand(s) in DEMANDS.md",
             "add at least one real test per demand", 4)
    elif not demands and tests == 0:
        _add(out, "tests", "tests", 1, "no tests found", "add real tests under tests/", 3)
    for rel, _, t, is_t in files:
        if is_t:
            continue
        for m in SECRET_RE.finditer(t):
            _add(out, "security", rel, _ln(t, m.start()), "possible hardcoded secret or API key",
                 "move it to an environment variable or a local config file that is in .gitignore", 4)
            break


# ---- entry -----------------------------------------------------------------------------------

def _check(d: Path, kind) -> Result:
    files = _load(d)
    out: list = []
    fams = _families(kind or "", files)
    if "android" in fams:
        _android(d, files, out)
    if "web" in fams:
        _web(d, files, out)
    if "desktop" in fams:
        _desktop(d, files, out)
    if "cli" in fams:
        _cli(d, files, out)
    _general(d, files, out)
    out.sort(key=lambda x: -x[5])
    total = sum(x[5] for x in out)
    score = max(0, 100 - total)
    lines = [f"ADVICE [{a}] {rel}:{ln} - {what} - {how}" for a, rel, ln, what, how, _ in out]
    if not lines:
        lines = ["no advice - looks professional"]
    return Result(ok=True, summary=f"{len(out)} advice items (score {score}/100)",
                  log=tail("\n".join(lines), 6000), artifacts=[],
                  details={"score": score, "families": sorted(fams), "items": len(out)})


def check(d, kind=None) -> Result:
    """Advice for app folder d. Never raises, never fails (ok is always True)."""
    try:
        return _check(Path(d), kind)
    except Exception as e:  # noqa: BLE001
        return Result(ok=True, summary=f"polish skipped ({e!r})", log=tail(traceback.format_exc(), 2000),
                      details={"score": None, "families": [], "items": 0})
