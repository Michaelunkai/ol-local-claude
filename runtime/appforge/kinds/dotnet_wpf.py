"""kind: dotnet-wpf - C# WPF desktop app (.NET 10, XAML, MVVM, xunit tests, no external packages).

Pipeline: build (Release + win-x64 publish) -> test (dotnet test) -> smoke (launch exe, read real
UIA texts) -> install (win_install) -> post_install (smoke the installed exe) -> rollback.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from common import Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir, tail, SKIP_DIRS

KIND = "dotnet-wpf"
DESCRIPTION = "C# WPF desktop app (.NET 10, XAML + MVVM): ViewModels, Core logic, xunit tests"
LANGUAGES = ["csharp", "xaml"]
GUIDE = """DOTNET-WPF PLAYBOOK (C# WPF desktop app, .NET 10, XAML + MVVM, no NuGet packages for the UI)
LAYOUT (from `appforge new dotnet-wpf "<Name>"`):
- src/<X>/<X>.csproj                  WinExe, UseWPF, net10.0-windows. Keep TargetFramework.
- src/<X>/App.xaml(.cs)               app entry. StartupUri=MainWindow.xaml. Do not change.
- src/<X>/MainWindow.xaml             ALL layout here: DockPanel / Grid / StackPanel + controls with Content/Text.
- src/<X>/MainWindow.xaml.cs          only InitializeComponent() + DataContext = new MainViewModel(...).
- src/<X>/ViewModels/MainViewModel.cs properties (INotifyPropertyChanged) + commands (ICommand).
- src/<X>/ViewModels/RelayCommand.cs ICommand helper. Do not change.
- src/<X>/Core/ItemStore.cs           pure logic + JSON save in %APPDATA%. NO WPF types in Core/ or ViewModels/.
- tests/<X>.Tests/                    xunit tests; they compile Core/ and ViewModels/ directly (no WPF reference).
RULES:
1. Every demand = a visible control with real text: Button Content="Add", TextBlock Text="...", TabItem Header.
   Set AutomationProperties.Name="..." on every control you add, or the UI check cannot read it.
2. Logic goes in Core/ or ViewModels/ first, with a test. No logic in code-behind. Use Command bindings.
3. Bindings: Text="{Binding NewItemText, UpdateSourceTrigger=PropertyChanged}",
   ItemsSource="{Binding Items}", Command="{Binding AddCommand}".
   A property used by a binding must raise PropertyChanged in its setter (see SetField).
4. Commands: new RelayCommand(execute, canExecute). After state changes call RaiseCanExecuteChanged().
5. Lists use ObservableCollection<string>. Refresh it from the store after each change (see Reload()).
6. Layout: DockPanel (StatusBar with DockPanel.Dock="Bottom", TabControl as the last child fills the rest).
   Grid with RowDefinitions/ColumnDefinitions and Grid.Row/Grid.Column on every child.
   StackPanel for button rows. Margin/Padding for spacing. Never an empty window.
7. Tabs: TabControl > TabItem Header="..." with real content. At least 2 tabs.
8. Never placeholder text: no "Hello World", "TODO", "Lorem", "sample". No MessageBox.Show in the start path.
9. With UseWPF, implicit usings bring System.Windows.Shapes, so `Path` is ambiguous. Write System.IO.Path.
VERIFY: `python appforge.py verify <dir>` (smells, build, test, smoke, demands). Read every FAIL line.
  test must show "Passed: N Failed: 0" with N>=1; smoke needs >=3 visible texts and a live window.
INSTALL: only after verify PASS: `python appforge.py install <dir>`.
PITFALLS: Grid child without Row/Column = stacked on top of each other; binding to a property with no
  PropertyChanged = UI never updates; missing AutomationProperties.Name = empty UI check;
  wrong TargetFramework vs installed SDK; blocking dialogs freeze the smoke test.
"""

WINDOW_WAIT = 15
BUILD_TIMEOUT = 900
EXE_EXT = ".exe"
PLACEHOLDER_WORDS = ("Hello World", "TODO", "Lorem", "Lorem ipsum")

DOTNET_DIR = r"F:\DevKit\sdk\dotnet10"   # intact SDK 10 (system C:\Program Files\dotnet SDK folders are broken)
WPF_RE = r"<UseWPF>\s*true"


def _env() -> dict:
    e = tool_env()
    if Path(DOTNET_DIR, "dotnet.exe").exists():
        e["PATH"] = DOTNET_DIR + ";" + e.get("PATH", "")
        e["DOTNET_ROOT"] = DOTNET_DIR
    return e


def _dn(args: list, cwd, timeout: int = BUILD_TIMEOUT):
    exe = str(Path(DOTNET_DIR, "dotnet.exe")) if Path(DOTNET_DIR, "dotnet.exe").exists() else "dotnet"
    return run([exe, *args], cwd=cwd, timeout=timeout, env=_env())


# ---------------------------------------------------------------- helpers
def _csprojs(d: Path):
    for p in Path(d).rglob("*.csproj"):
        if not any(part in SKIP_DIRS for part in p.relative_to(d).parts[:-1]):
            yield p


def _app_csproj(d: Path) -> Path | None:
    """The WPF app project (UseWPF + OutputType WinExe)."""
    for p in _csprojs(d):
        txt = p.read_text(encoding="utf-8", errors="replace")
        if re.search(WPF_RE, txt) and re.search(r"<OutputType>\s*WinExe", txt):
            return p
    return None


def _test_csproj(d: Path) -> Path | None:
    for p in _csprojs(d):
        if "Tests" in p.stem or "tests" in [x.lower() for x in p.relative_to(d).parts]:
            return p
    return None


def _app_name(d: Path, opts: dict | None = None) -> str:
    if opts and opts.get("name"):
        return str(opts["name"])
    try:
        meta = json.loads((d / ".appforge.json").read_text(encoding="utf-8"))
        if meta.get("name"):
            return str(meta["name"])
    except Exception:  # noqa: BLE001
        pass
    return d.name


def _title_re(name: str) -> str:
    return ".*" + re.escape(name) + ".*"


def _parse_test_counts(out: str) -> tuple[int, int]:
    """Parse 'Passed: N' / 'Failed: N' from the VS/xunit summary. Returns (passed, failed)."""
    passed = failed = -1
    for m in re.finditer(r"Passed:\s*(\d+)", out):
        passed = max(passed, int(m.group(1)))
    for m in re.finditer(r"Failed:\s*(\d+)", out):
        failed = max(failed, int(m.group(1)))
    if passed < 0:
        m = re.search(r"Total tests:\s*(\d+)", out)
        if m:
            passed = int(m.group(1))
    if failed < 0:
        m = re.search(r"(\d+)\s+Failed", out)
        failed = int(m.group(1)) if m else 0
    return max(passed, 0), max(failed, 0)


def _win_install():
    try:
        import win_install  # noqa: PLC0415  (appforge/win_install.py)
        return win_install
    except Exception:  # noqa: BLE001
        return None


def _smoke_path(d: Path, exe: Path, name: str, opts: dict, label: str) -> Result:
    """Launch the exe through win_install.smoke_gui (UIA texts + screenshot) and apply the 3-text rule."""
    wi = _win_install()
    if wi is None or not hasattr(wi, "smoke_gui"):
        return Result(False, f"{label}: win_install.smoke_gui missing - cannot read the UI")
    try:
        r = wi.smoke_gui(target=str(exe), title_re=_title_re(name), wait=WINDOW_WAIT,
                         shot_dir=str(evidence_dir(d)))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"{label}: win_install.smoke_gui crashed: {e!r}")
    det = dict(getattr(r, "details", None) or {})
    texts = det.get("texts") or []
    ok = bool(getattr(r, "ok", False))
    if not ok or len(texts) < 3:
        return Result(False, f"{label}: {len(texts)} texts, window check failed: {getattr(r, 'summary', '')}",
                      log=repr(texts), details=det)
    return Result(True, f"{label} (UIA): {len(texts)} texts in '{det.get('window_title', '')}'",
                  details=det)


# ---------------------------------------------------------------- protocol
def detect(d: Path) -> int:
    for p in _csprojs(Path(d)):
        try:
            txt = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if re.search(WPF_RE, txt):
            return 80
    return 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        mapping = names(name)
        written = substitute_tree(TEMPLATES / KIND, Path(d), mapping)
        return Result(True, f"scaffolded {len(written)} files for '{name}'",
                      artifacts=[str(p) for p in written])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    app = _app_csproj(d)
    if not app:
        return Result(False, "no WPF app .csproj (UseWPF + OutputType WinExe) found under " + str(d))
    x = app.stem
    rc, out = _dn(["build", str(app), "-c", "Release"], cwd=d, timeout=BUILD_TIMEOUT)
    if rc != 0:
        return Result(False, f"dotnet build failed (rc {rc}): see errors below", log=tail(out, 6000))
    pub = d / "publish"
    rc, out2 = _dn(["publish", str(app), "-c", "Release", "-r", "win-x64",
                    "--self-contained", "false", "-o", str(pub)], cwd=d, timeout=BUILD_TIMEOUT)
    if rc != 0:
        return Result(False, f"dotnet publish failed (rc {rc})", log=tail(out + out2, 6000))
    exe = pub / (x + EXE_EXT)
    if not exe.exists():
        return Result(False, f"publish produced no {exe.name} in {pub}", log=tail(out2, 6000))
    return Result(True, f"built + published {exe.name}", log=tail(out2, 6000), artifacts=[str(exe)])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    tp = _test_csproj(d)
    if not tp:
        return Result(False, "no test project (tests/<X>.Tests/*.csproj) found", details={"tests": 0})
    rc, out = _dn(["test", str(tp), "-c", "Release", "--logger", "console;verbosity=normal"],
                  cwd=d, timeout=BUILD_TIMEOUT)
    passed, failed = _parse_test_counts(out)
    details = {"tests": passed, "failed": failed}
    if rc != 0 or failed > 0:
        return Result(False, f"tests FAILED: Passed: {passed} Failed: {failed} (rc {rc})",
                      log=tail(out, 6000), details=details)
    if passed == 0:
        return Result(False, "0 tests ran - add real tests in tests/", log=tail(out, 6000), details=details)
    return Result(True, f"Passed: {passed} Failed: {failed}", log=tail(out, 1500), details=details)


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    exe = next((Path(a) for a in build_res.artifacts if str(a).lower().endswith(EXE_EXT)), None)
    if not exe or not exe.exists():
        return Result(False, "smoke: no built exe to launch (build first)")
    return _smoke_path(d, exe, _app_name(d, opts), opts, "smoke")


def install(d: Path, opts: dict, build_res: Result) -> Result:
    wi = _win_install()
    if wi is None or not hasattr(wi, "install_app"):
        return Result(False, "win_install module missing")
    d = Path(d)
    name = _app_name(d, opts)
    pub = d / "publish"
    exe_src = next((Path(a) for a in build_res.artifacts if str(a).lower().endswith(EXE_EXT)), None)
    if exe_src is None or not exe_src.exists():
        return Result(False, "install: no built exe (run verify first)")
    try:
        r = wi.install_app(name, pub, exe_src.name, KIND)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install_app crashed: {e!r}")
    ok = bool(getattr(r, "ok", False))
    det = dict(getattr(r, "details", None) or {})
    exe_path = det.get("target") or ""
    if ok and exe_path:
        (d / ".appforge").mkdir(exist_ok=True)
        (d / ".appforge" / "installed.json").write_text(
            json.dumps({"exe": exe_path, "name": name}, indent=1), encoding="utf-8")
    return Result(ok, getattr(r, "summary", "install_app returned"), log=getattr(r, "log", "") or "",
                  artifacts=[exe_path] if exe_path else [], details=det)


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    p = d / ".appforge" / "installed.json"
    if not p.exists():
        return Result(False, "post_install: no installed.json (install did not record the exe)")
    meta = json.loads(p.read_text(encoding="utf-8"))
    exe = Path(meta["exe"])
    if not exe.exists():
        return Result(False, f"post_install: installed exe missing: {exe}")
    name = meta.get("name") or _app_name(d, opts)
    return _smoke_path(d, exe, name, opts, "post-install")


def rollback(d: Path, opts: dict) -> Result:
    wi = _win_install()
    if wi is None or not hasattr(wi, "rollback_app"):
        return Result(False, "win_install module missing")
    name = _app_name(Path(d), opts)
    try:
        return wi.rollback_app(name)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"rollback_app crashed: {e!r}")


def smells(d: Path) -> Result:
    d = Path(d)
    problems = []
    src = d / "src"
    if not src.exists():
        return Result(False, "smells: no src/ folder")
    xaml = next(src.rglob("MainWindow.xaml"), None)
    if xaml is None:
        problems.append("no MainWindow.xaml (the window)")
    else:
        t = xaml.read_text(encoding="utf-8", errors="replace")
        n_ctrl = len(re.findall(r"<(Button|TextBox|TextBlock|ListView|ListBox|DataGrid|TabItem|CheckBox)\b", t))
        if n_ctrl < 3:
            problems.append(f"MainWindow.xaml has only {n_ctrl} visible control(s): the window will look empty")
        if "Title=" not in t:
            problems.append("MainWindow.xaml sets no Title: no window title to check")
    vm = next(src.rglob("MainViewModel.cs"), None)
    if vm is None:
        problems.append("no ViewModels/MainViewModel.cs (logic for the window)")
    elif "INotifyPropertyChanged" not in vm.read_text(encoding="utf-8", errors="replace"):
        problems.append("MainViewModel.cs does not implement INotifyPropertyChanged: bindings will not update")
    for f in list(src.rglob("*.cs")) + list(src.rglob("*.xaml")):
        if any(part in SKIP_DIRS for part in f.relative_to(d).parts[:-1]):
            continue
        t = f.read_text(encoding="utf-8", errors="replace")
        for w in PLACEHOLDER_WORDS:
            if w in t:
                problems.append(f"{f.relative_to(d)} contains placeholder '{w}'")
                break
    if problems:
        return Result(False, f"{len(problems)} empty-app smell(s)", log="\n".join(problems))
    return Result(True, "no empty-app smells (window controls present, no placeholders)")
