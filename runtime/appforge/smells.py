"""appforge smells - find EMPTY / FAKE / UNFINISHED app code in any language.

check(d, kind=None) -> Result. Never raises. Walks common.source_files(d).
FAIL = hard fail (file:line + one-line fix hint). WARN = reported, ok stays True.
"""
from __future__ import annotations

import ast
import re
import traceback
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

from common import Result, source_files, tail, TEXT_EXT, SKIP_DIRS as SKIP_DIRS_ALL

MAX_BYTES = 1_000_000
MIN_SOURCE_LINES = 40
BIG_FILE_LINES = 1500
SKIP_NAMES = {"demands.md", "license", "license.txt", "license.md", "copying", ".appforge.json"}
TEST_DIRS = {"test", "tests", "__tests__", "androidtest", "spec", "specs"}
TEST_NAME_RE = re.compile(r"(^test_.*\.py$|_test\.(py|go)$|Tests?\.(kt|java|cs)$|\.(test|spec)\.[cm]?[jt]sx?$)", re.I)
TEST_MARK_RE = re.compile(r"@Test\b|#\[test\]|\bdef test_|\bfunc Test\w*\(|\bdescribe\(")

PHRASES = ("Hello World", "Hello, World", "Hello Android", "Lorem ipsum", "placeholder text",
           "coming soon", "sample text", "Your content here", "Not implemented", "NotImplementedError")
PHRASE_RE = re.compile("|".join(re.escape(p) for p in PHRASES), re.I)
TODO_RE = re.compile(r"(?:#|//|/\*|<!--|--|;|\*)\s*(?:TODO|FIXME)\b")
KT_TODO_RE = re.compile(r"\bTODO\s*\(")
RUST_STUB_RE = re.compile(r"\b(?:todo|unimplemented)!\s*\(")
GO_STUB_RE = re.compile(r'panic\(\s*"[^"]*not implemented', re.I)
THROW_NI_RE = re.compile(r'throw\s+new\s+NotImplementedException\b|'
                         r'throw\s+new\s+UnsupportedOperationException\s*\(\s*"[^"]*not implemented', re.I)
ABSTRACT_HINT_RE = re.compile(r"abstractmethod|\bProtocol\b|\bABC\b|ABCMeta")
JS_SUFFIXES = {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"}
JS_EXPORT_FN_RE = re.compile(r"export\s+(?:default\s+)?(?:async\s+)?function\s*\*?\s*\w*\s*\([^)]*\)"
                             r"\s*(?::[^{};]+)?\{\s*\}")
JS_EXPORT_ARROW_RE = re.compile(r"export\s+const\s+\w+\s*(?::[^=]+)?=\s*(?:async\s*)?(?:\([^)]*\)|\w+)"
                                r"\s*(?::[^=]+)?=>\s*\{\s*\}")
ACT_CLASS_RE = re.compile(r"^\s*(?:(?:public|open|internal|final|static|private)\s+)*class\s+\w+[^{\n]*?"
                          r"\b\w*Activity\b", re.M)
ACT_OK_RE = re.compile(r"setContent\b|setContentView\b|loadUrl\b|ComposeView|\binflate\b|setView\b")
KT_EMPTY_CONTENT_RE = re.compile(r"setContent\s*\{\s*\}")
TK_MAINLOOP_RE = re.compile(r"\.mainloop\s*\(|^\s*mainloop\s*\(", re.M)
TK_WIDGET_RE = re.compile(r"\b(?:Label|Button|Entry|Text|Canvas|Frame|Listbox|Checkbutton|Radiobutton|Scale|"
                          r"Spinbox|Menu|Scrollbar|Message|LabelFrame|PanedWindow|Toplevel|OptionMenu|"
                          r"Treeview|Notebook|Combobox)\s*\(")
WF_FORM_RE = re.compile(r"class\s+\w+\s*:\s*(?:System\.Windows\.Forms\.)?Form\b")
FLUTTER_ACT_RE = re.compile(r":\s*Flutter\w*Activity\b")
DART_THROW_RE = re.compile(r"throw\s+UnimplementedError\s*\(")
DART_EMPTY_BUILD_RE = re.compile(
    r"Widget\s+build\s*\([^)]*\)\s*\{\s*return\s+(?:const\s+)?(?:Container|SizedBox)\(\s*\)\s*;\s*\}"
    r"|Widget\s+build\s*\([^)]*\)\s*=>\s*(?:const\s+)?(?:Container|SizedBox)\(\s*\)\s*;")
FLUTTER_SKIP_DIRS = {"android", "ios", "windows", "linux", "macos", "web", "build", ".dart_tool"}
MEDIA_TAGS = {"img", "svg", "canvas", "video", "audio", "iframe", "input", "button", "textarea",
              "select", "object", "embed"}


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _safe_read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _is_test(rel: str) -> bool:
    parts = rel.lower().split("/")
    if any(p in TEST_DIRS for p in parts[:-1]):
        return True
    return bool(TEST_NAME_RE.search(parts[-1]))


def _nm(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return _nm(node.func)
    return ""


def _is_ni_stmt(s) -> bool:
    if isinstance(s, ast.Pass):
        return True
    if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and s.value.value is Ellipsis:
        return True
    if isinstance(s, ast.Raise) and s.exc is not None and _nm(s.exc) == "NotImplementedError":
        return True
    return False


def _py_stubs(text: str) -> list:
    """(lineno, name) of functions whose real body is only pass / ... / raise NotImplementedError."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    out = []

    def visit(node, skip):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, ast.ClassDef):
                bases = {_nm(b) for b in ch.bases}
                proto = any(b in ("ABC", "Protocol") or b.endswith("Protocol") for b in bases)
                visit(ch, skip or proto)
            elif isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decs = {_nm(x) for x in ch.decorator_list}
                body = list(ch.body)
                if (body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant)
                        and isinstance(body[0].value.value, str)):
                    body = body[1:]  # docstring
                if not skip and body and not (decs & {"abstractmethod", "overload"}) \
                        and all(_is_ni_stmt(s) for s in body):
                    out.append((ch.lineno, ch.name))
                visit(ch, skip)
            else:
                visit(ch, skip)

    visit(tree, False)
    return out


class _BodyParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_body = False
        self.has_body = False
        self.raw = 0          # inside script/style
        self.render = False   # a script or media/UI tag exists
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag == "body":
            self.in_body = self.has_body = True
        elif tag in ("script", "style"):
            self.raw += 1
            if tag == "script":
                self.render = True
        elif tag in MEDIA_TAGS and self.in_body:
            self.render = True

    def handle_endtag(self, tag):
        if tag == "body":
            self.in_body = False
        elif tag in ("script", "style") and self.raw:
            self.raw -= 1

    def handle_data(self, data):
        if self.in_body and not self.raw and data.strip():
            self.text.append(data.strip())


def _hits(f: Path, rel: str, text: str, suf: str) -> list:
    """Return [(line, message)] for every FAIL rule that matches this file."""
    out = []
    abstractish = bool(ABSTRACT_HINT_RE.search(text))
    for i, line in enumerate(text.splitlines(), 1):
        m = PHRASE_RE.search(line)
        if m and not (abstractish and m.group(0).lower() == "notimplementederror"):
            out.append((i, f"placeholder text '{m.group(0)}' -> replace with the real content/logic for this feature"))
        if TODO_RE.search(line):
            out.append((i, "TODO/FIXME comment -> implement it now, then delete the comment"))
        if suf in (".kt", ".kts") and KT_TODO_RE.search(line):
            out.append((i, "Kotlin TODO() stub -> write the real body"))
        if suf == ".rs" and RUST_STUB_RE.search(line):
            out.append((i, "Rust todo!/unimplemented! stub -> write the real body"))
        if suf == ".go" and GO_STUB_RE.search(line):
            out.append((i, 'Go panic("not implemented") stub -> write the real body'))
        if suf in (".cs", ".java", ".kt") and THROW_NI_RE.search(line):
            out.append((i, "NotImplemented exception stub -> write the real body"))

    if suf in JS_SUFFIXES:
        for rx in (JS_EXPORT_FN_RE, JS_EXPORT_ARROW_RE):
            for m in rx.finditer(text):
                out.append((_line_of(text, m.start()), "exported function has an empty body -> implement it"))

    if suf in (".kt", ".kts"):
        for m in KT_EMPTY_CONTENT_RE.finditer(text):
            out.append((_line_of(text, m.start()), "empty setContent { } -> put the real Compose UI inside"))

    if suf in (".kt", ".java"):
        for m in ACT_CLASS_RE.finditer(text):
            decl = text[m.start(): text.find("\n", m.start()) if "\n" in text[m.start():] else len(text)]
            if "abstract" in decl or FLUTTER_ACT_RE.search(decl):
                continue  # Flutter draws the UI itself through FlutterActivity
            if not ACT_OK_RE.search(text):
                out.append((_line_of(text, m.start()),
                            "Activity never sets a UI (no setContent/setContentView/loadUrl) -> "
                            "call setContent { ... } with real screens"))
            break

    if suf == ".dart":
        for i, line in enumerate(text.splitlines(), 1):
            if DART_THROW_RE.search(line):
                out.append((i, "UnimplementedError stub -> write the real body"))
        for m in DART_EMPTY_BUILD_RE.finditer(text):
            out.append((_line_of(text, m.start()),
                        "build() returns an empty Container()/SizedBox() -> build the real widget tree"))

    if suf == ".py":
        for ln, name in _py_stubs(text):
            out.append((ln, f"stub function '{name}' has no real body -> implement it "
                            "(pass / ... / NotImplementedError is not allowed)"))
        m = TK_MAINLOOP_RE.search(text)
        if m and not TK_WIDGET_RE.search(text):
            out.append((_line_of(text, m.start()),
                        "tkinter mainloop with no widgets -> add the screen's widgets (Label/Button/Entry)"))

    if suf in (".html", ".htm"):
        p = _BodyParser()
        try:
            p.feed(text)
            p.close()
        except Exception:  # noqa: BLE001
            pass
        if p.has_body and not p.text and not p.render:
            idx = max(text.lower().find("<body"), 0)
            out.append((_line_of(text, idx), "HTML <body> has no visible text or UI -> add the real page content"))

    if suf == ".xml" and any(x.startswith("layout") for x in rel.lower().split("/")[:-1]):
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            root = None
        if root is not None and len(list(root)) == 0:
            out.append((1, "empty layout (root view has no children) -> add the screen's views"))

    if suf == ".cs" and not rel.lower().endswith(".designer.cs"):
        m = WF_FORM_RE.search(text)
        if m and "Controls.Add" not in text:
            dtext = _safe_read(f.with_name(f.stem + ".Designer.cs"))
            if "Controls.Add" not in dtext:
                out.append((_line_of(text, m.start()),
                            "WinForms Form has no controls (no Controls.Add) -> add the UI controls "
                            "in InitializeComponent"))
    return out


def _flutter_skip(rel: str) -> bool:
    top = rel.split("/", 1)[0]
    if top == "web":
        return rel != "web/index.html"
    return top in FLUTTER_SKIP_DIRS


def _candidates(d: Path, flutter: bool):
    """Text source files plus Dart files (common.TEXT_EXT has no .dart)."""
    seen_paths = set()
    for f in list(source_files(d)) + list(d.rglob("*.dart")):
        if f in seen_paths or not f.is_file():
            continue
        seen_paths.add(f)
        rel = f.relative_to(d).as_posix()
        if any(p in SKIP_DIRS_ALL for p in rel.split("/")[:-1]):
            continue
        if flutter and _flutter_skip(rel):
            continue
        yield f


def _check(d: Path, kind=None) -> Result:
    fails: list = []
    warns: list = []
    seen = 0
    src_lines = 0
    has_tests = False
    flutter = kind == "flutter-app" or (d / "pubspec.yaml").exists()
    for f in _candidates(d, flutter):
        rel = f.relative_to(d).as_posix()
        low = f.name.lower()
        suf = f.suffix.lower()
        if low.startswith("readme") or low in SKIP_NAMES or low.endswith(".md") or \
                (suf not in TEXT_EXT and suf != ".dart"):
            continue
        try:
            if f.stat().st_size > MAX_BYTES:
                continue
        except OSError:
            continue
        text = _safe_read(f)
        seen += 1
        if TEST_MARK_RE.search(text) or _is_test(rel):
            has_tests = True
        if _is_test(rel):
            continue  # test code and expected data are never scanned for smells
        lines = text.splitlines()
        src_lines += sum(1 for ln in lines if ln.strip())
        if len(lines) > BIG_FILE_LINES:
            warns.append(f"{rel} is very large ({len(lines)} lines) -> split it into modules")
        for line, msg in _hits(f, rel, text, suf):
            fails.append(f"{rel}:{line} {msg}")

    if seen == 0:
        fails.append("app: no source files found -> write the app code before verify")
    else:
        if src_lines < MIN_SOURCE_LINES:
            warns.append(f"app is tiny ({src_lines} source lines) -> make sure every demand is implemented")
        if not has_tests:
            warns.append("no test files found -> add real tests (tests/ folder)")

    lines_out = [f"FAIL {x}" for x in fails] + [f"WARN {x}" for x in warns]
    if not lines_out:
        lines_out = ["no empty, fake or unfinished code found"]
    return Result(ok=not fails, summary=f"{len(fails)} FAIL, {len(warns)} WARN",
                  log=tail("\n".join(lines_out), 6000), artifacts=[],
                  details={"fails": fails, "warns": warns, "source_lines": src_lines})


def check(d, kind=None) -> Result:
    """Scan app folder d for empty/fake/unfinished code. Never raises."""
    try:
        return _check(Path(d), kind)
    except Exception as e:  # noqa: BLE001
        return Result(ok=False, summary=f"smells crashed: {e!r}",
                      log=tail(traceback.format_exc(), 3000), details={"fails": [f"smells crashed: {e!r}"], "warns": []})
