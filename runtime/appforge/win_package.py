"""appforge Windows release packaging: portable zip + Inno Setup 6 installer, every non-Android kind.

package(d, kind, name) -> Result(artifacts=[release/<slug>-portable.zip, release/<slug>-setup.exe])
Per-user install (no admin) to %LOCALAPPDATA%/Programs/AppForge/<slug>. Never raises.
Shapes:
  exe      GUI or CLI .exe (CLIs also get a user PATH entry)
  cmd      CLI launcher <slug>.cmd on user PATH (java / python / node)
  pyw      python GUI via pythonw
  html     static web app in Edge app-mode shortcut
  jar      java GUI jar via javaw
  electron electron.exe with the app folder
  ps       PowerShell module installed to Documents\\(Windows)PowerShell\\Modules
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import uuid
import zipfile
from pathlib import Path

from common import Result, run, names, tail, JAVA_HOME

RELEASE = "release"
PUBLISHER = "AppForge"
APP_NS = uuid.UUID("6f1c2d3e-4a5b-4c6d-8e7f-90a1b2c3d4e5")
BASE_SKIP = {".appforge", "release", "tests", "__pycache__", ".git", ".venv", "venv", ".idea", ".vs",
             "build", "publish", "target", "obj", "_stage"}
SKIP_FILES = {"DEMANDS.md"}
SKIP_PATTERNS = ("*.test.*", "*.spec.*", "*.pyc", "*.pdb", "*.iss")
PYW_CANDIDATES = ("main.py", "app.py", "app.pyw")
ISCC_PATHS = (r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe",
              r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
              r"C:\Program Files\Inno Setup 6\ISCC.exe")
SUPPORTED = ("dotnet-winforms", "dotnet-wpf", "dotnet-console", "rust-cli", "go-cli", "cpp-cmake",
             "java-cli", "java-gui", "python-cli", "python-gui", "python-qt", "python-game",
             "python-web", "node-cli", "node-server", "electron-app", "web-app", "web-game",
             "web-react", "flutter-app", "ps-module")


# ---------------------------------------------------------------- helpers
def _meta(d: Path) -> dict:
    try:
        return json.loads((Path(d) / ".appforge.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _find_iscc() -> str | None:
    for c in [shutil.which("ISCC.exe")] + [os.path.expandvars(p) for p in ISCC_PATHS]:
        if c and Path(c).is_file():
            return str(c)
    return None


def _install_iscc() -> str | None:
    """Install Inno Setup 6 silently with winget (full path first); returns ISCC.exe or None."""
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    winget = Path(local, "Microsoft", "WindowsApps", "winget.exe")
    exe = str(winget) if winget.exists() else (shutil.which("winget") or "winget")
    run([exe, "install", "-e", "--id", "JRSoftware.InnoSetup", "--silent",
         "--accept-package-agreements", "--accept-source-agreements"], timeout=900)
    return _find_iscc()


def _copy_tree(src: Path, dst: Path, skip=BASE_SKIP) -> int:
    n = 0
    for root, dirs, files in os.walk(src):
        dirs[:] = [x for x in dirs if x not in skip]
        rel = Path(root).relative_to(src)
        for f in files:
            if f in SKIP_FILES or any(fnmatch.fnmatch(f, p) for p in SKIP_PATTERNS):
                continue
            (dst / rel).mkdir(parents=True, exist_ok=True)
            shutil.copy2(Path(root) / f, dst / rel / f)
            n += 1
    return n


def _pick_exe(folder: Path, slug: str) -> Path | None:
    exes = sorted(Path(folder).glob("*.exe"))
    for e in exes:
        if e.stem.lower() == slug.lower():
            return e
    return exes[0] if exes else None


def _rust_crate(d: Path) -> str | None:
    try:
        txt = (Path(d) / "Cargo.toml").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r'(?ms)^\[package\].*?^name\s*=\s*"([^"]+)"', txt)
    return m.group(1) if m else None


def _pkg_json(d: Path) -> dict:
    try:
        return json.loads((Path(d) / "package.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _pkg_pkg(d: Path) -> str | None:
    """Python package dir with __main__.py (run with `python -m`)."""
    for p in sorted(Path(d).iterdir()):
        if p.is_dir() and (p / "__main__.py").exists() and (p / "__init__.py").exists():
            return p.name
    return None


def _publish_exe(folder: Path, slug: str) -> Path | None:
    """Exe in a dotnet publish dir: one that has a runtimeconfig.json next to it."""
    exes = [e for e in sorted(folder.glob("*.exe")) if (folder / (e.stem + ".runtimeconfig.json")).exists()]
    for e in exes:
        if e.stem.lower() == slug.lower():
            return e
    return exes[0] if exes else None


# ---------------------------------------------------------------- stage per kind
def _prepare(d: Path, kind: str, name: str, stage: Path) -> tuple[dict | None, str]:
    """Copy the shippable payload of a verified project into `stage`. Returns (spec, error)."""
    d = Path(d)
    meta = _meta(d)
    app = name or meta.get("name") or d.name
    slug = names(app)["__APP_SLUG__"]
    version = str(meta.get("version") or "1.0.0")
    spec = {"kind": kind, "app": app, "slug": slug, "version": version, "stage": stage,
            "out": d / RELEASE, "mode": "exe", "entry": "", "path_add": False, "gui": True,
            "icon": False, "modules": []}
    stage.mkdir(parents=True, exist_ok=True)

    if kind in ("dotnet-winforms", "dotnet-wpf", "dotnet-console"):
        pub = d / "publish"
        exe = _publish_exe(pub, slug) if pub.is_dir() else None
        if not exe:
            return None, "no published exe in publish/ - run `appforge verify` first"
        _copy_tree(pub, stage, skip=set())
        spec.update(entry=exe.name, gui=kind != "dotnet-console", path_add=kind == "dotnet-console")
    elif kind == "rust-cli":
        crate = _rust_crate(d)
        exe = d / "target" / "release" / f"{crate}.exe" if crate else None
        if not exe or not exe.exists():
            return None, "release exe missing - run `appforge verify` first"
        shutil.copy2(exe, stage / exe.name)
        spec.update(entry=exe.name, path_add=True, gui=False)
    elif kind == "go-cli":
        exe = _pick_exe(d / "bin", slug)
        if not exe:
            return None, "bin/*.exe missing - run `appforge verify` first"
        shutil.copy2(exe, stage / exe.name)
        spec.update(entry=exe.name, path_add=True, gui=False)
    elif kind == "cpp-cmake":
        exe = _pick_exe(d / "build", slug)
        if not exe:
            return None, "build/*.exe missing - run `appforge verify` first"
        for f in (d / "build").iterdir():
            if f.is_file() and f.suffix.lower() in (".exe", ".dll"):
                shutil.copy2(f, stage / f.name)
        spec.update(entry=exe.name, path_add=True, gui=False)
    elif kind == "java-cli":
        jars = sorted((d / "build").glob("*.jar"))
        if not jars:
            return None, "build/*.jar missing - run `appforge verify` first"
        shutil.copy2(jars[0], stage / jars[0].name)
        java = Path(JAVA_HOME or "", "bin", "java.exe")
        jexe = str(java) if java.is_file() else "java"
        (stage / f"{slug}.cmd").write_text(
            f'@echo off\r\n"{jexe}" -jar "%~dp0{jars[0].name}" %*\r\n', encoding="ascii")
        spec.update(entry=f"{slug}.cmd", path_add=True, gui=False)
    elif kind == "java-gui":
        jars = sorted((d / "build").glob("*.jar"))
        if not jars:
            return None, "build/*.jar missing - run `appforge verify` first"
        shutil.copy2(jars[0], stage / jars[0].name)
        javaw = Path(JAVA_HOME or "", "bin", "javaw.exe")
        spec.update(mode="jar", entry=jars[0].name, jarw=str(javaw) if javaw.is_file() else "javaw.exe")
    elif kind in ("python-gui", "python-qt", "python-game"):
        entry = meta.get("entry") if meta.get("entry") and (d / meta["entry"]).exists() else None
        entry = entry or next((c for c in ("app.pyw",) + PYW_CANDIDATES if (d / c).exists()), None)
        if not entry:
            return None, "python entry script missing (app.pyw / main.py)"
        _copy_tree(d, stage, skip=BASE_SKIP | {"bin", "dist", "node_modules"})
        spec.update(mode="pyw", entry=entry)
    elif kind in ("python-cli", "python-web"):
        pkg = _pkg_pkg(d)
        script = "run.py" if kind == "python-web" and (d / "run.py").exists() else \
            next((c for c in PYW_CANDIDATES[:2] if (d / c).exists()), None)
        if not pkg and not script:
            return None, "no runnable entry: need <pkg>/__main__.py or main.py"
        _copy_tree(d, stage, skip=BASE_SKIP | {"bin", "dist", "node_modules"})
        if pkg:
            body = f'pushd "%~dp0"\r\npython -m {pkg} %*\r\npopd\r\n'
        else:
            body = f'python "%~dp0{script}" %*\r\n'
        (stage / f"{slug}.cmd").write_text("@echo off\r\n" + body, encoding="ascii")
        spec.update(entry=f"{slug}.cmd", path_add=True, gui=False)
    elif kind in ("node-cli", "node-server"):
        pj = _pkg_json(d)
        if kind == "node-cli":
            bins = pj.get("bin") or {}
            rel = bins if isinstance(bins, str) else (next(iter(bins.values()), "") if bins else "")
            if not rel:
                return None, "package.json has no bin entry"
        else:
            rel = pj.get("main") or next((c for c in ("server.js", "index.js", "server.mjs") if (d / c).exists()), "")
            if not rel:
                return None, "no server entry (package.json main / server.js)"
        if not (d / rel).exists():
            return None, f"entry {rel} missing"
        _copy_tree(d, stage, skip=BASE_SKIP - {"build"})
        (stage / f"{slug}.cmd").write_text(f'@echo off\r\nnode "%~dp0{rel}" %*\r\n', encoding="ascii")
        spec.update(entry=f"{slug}.cmd", path_add=True, gui=False)
    elif kind == "electron-app":
        exe_rel = Path("node_modules/electron/dist/electron.exe")
        if not (d / exe_rel).exists():
            return None, "node_modules/electron/dist/electron.exe missing - run `appforge verify` first"
        _copy_tree(d, stage, skip=BASE_SKIP - {"build"})
        spec.update(mode="electron", entry=exe_rel.as_posix())
    elif kind in ("web-app", "web-game"):
        if not (d / "index.html").is_file():
            return None, "index.html missing at project root"
        _copy_tree(d, stage, skip=BASE_SKIP | {"bin", "dist", "node_modules"})
        spec.update(mode="html", entry="index.html")
    elif kind == "web-react":
        dist = d / "dist"
        if not (dist / "index.html").is_file():
            return None, "dist/index.html missing - run `appforge verify` first"
        _copy_tree(dist, stage, skip=set())
        spec.update(mode="html", entry="index.html")
    elif kind == "flutter-app":
        runner = d / "build" / "windows" / "x64" / "runner" / "Release"
        if not runner.is_dir():
            return None, "build/windows/x64/runner/Release missing - run `appforge verify` first"
        pub = re.search(r"^name:\s*(\S+)", (d / "pubspec.yaml").read_text(encoding="utf-8", errors="replace"), re.M)
        exe = _pick_exe(runner, pub.group(1) if pub else slug)
        if not exe:
            return None, "no .exe in the Flutter Windows Release folder"
        _copy_tree(runner, stage, skip=set())
        spec["entry"] = exe.name
    elif kind == "ps-module":
        manifests = [p for p in d.rglob("*.psd1") if not any(x in BASE_SKIP for x in p.relative_to(d).parts[:-1])]
        if not manifests:
            return None, "no module manifest (<Name>/<Name>.psd1) found"
        mdir, mname = manifests[0].parent, manifests[0].stem
        _copy_tree(mdir, stage / mname, skip=BASE_SKIP | {"bin", "dist", "node_modules"})
        spec.update(mode="ps", gui=False, modules=[mname])
    else:
        return None, f"release packaging not supported for kind '{kind}' (supported: {', '.join(SUPPORTED)})"

    icon_rel = meta.get("icon")
    if icon_rel and (d / icon_rel).is_file() and str(icon_rel).lower().endswith(".ico"):
        shutil.copy2(d / icon_rel, stage / "app.ico")
        spec["icon"] = True
    m = spec["mode"]
    lines = [f"{app} {version}", "", "Portable build by AppForge.", ""]
    if m == "pyw":
        lines.append(f"Run: {spec['entry']} with pythonw (needs Python).")
    elif m == "html":
        lines.append("Run: open index.html in any browser (works offline).")
    elif m == "ps":
        lines.append("Module: " + ", ".join(spec["modules"]) + " (Import-Module after install).")
    elif spec["path_add"]:
        lines.append(f"Run from a terminal: {spec['entry']}")
    else:
        lines.append(f"Run: {spec['entry']}")
    (stage / "README.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return spec, ""


# ---------------------------------------------------------------- Inno Setup script
_HEAD = r"""; generated by appforge win_package.py
#define MyAppName "@NAME@"
#define MyAppVersion "@VERSION@"
#define MyAppPublisher "@PUBLISHER@"

[Setup]
AppId={{@GUID@}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\AppForge\@SLUG@
DefaultGroupName=AppForge
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=@OUT@
OutputBaseFilename=@SLUG@-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#MyAppName}@ICONLINE@
ChangesEnvironment=@CHANGESENV@
"""

_CODE_PYW = r"""
function PyW(Param: String): String;
var P: String;
begin
  P := FileSearch('pythonw.exe', GetEnv('PATH'));
  if P = '' then P := FileSearch('pythonw.cmd', GetEnv('PATH'));
  if P = '' then P := FileSearch('pyw.exe', GetEnv('PATH'));
  if P = '' then P := 'pythonw.exe';
  Result := P;
end;
"""

_CODE_HTML = r"""
function EdgeExe(Param: String): String;
begin
  Result := ExpandConstant('{pf32}\Microsoft\Edge\Application\msedge.exe');
  if not FileExists(Result) then Result := ExpandConstant('{pf}\Microsoft\Edge\Application\msedge.exe');
end;

function AppUrl(Param: String): String;
var S: String;
begin
  S := ExpandConstant('{app}\index.html');
  StringChange(S, '\', '/');
  Result := 'file:///' + S;
end;
"""

_CODE_PATH = r"""
procedure CurStepChanged(CurStep: TSetupStep);
var P, D: String;
begin
  if CurStep = ssPostInstall then
  begin
    D := ExpandConstant('{app}');
    if not RegQueryStringValue(HKCU, 'Environment', 'Path', P) then P := '';
    if Pos(';' + Lowercase(D) + ';', ';' + Lowercase(P) + ';') = 0 then
    begin
      if P = '' then P := D else P := P + ';' + D;
      RegWriteExpandStringValue(HKCU, 'Environment', 'Path', P);
    end;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var P, D: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    D := ExpandConstant('{app}');
    if RegQueryStringValue(HKCU, 'Environment', 'Path', P) then
    begin
      StringChange(P, ';' + D, '');
      StringChange(P, D + ';', '');
      StringChange(P, D, '');
      RegWriteExpandStringValue(HKCU, 'Environment', 'Path', P);
    end;
  end;
end;
"""


def _launch(spec: dict) -> tuple[str, str]:
    """(Filename, Parameters) for shortcuts and the post-install Run, in Inno quoting."""
    m, entry = spec["mode"], spec["entry"]
    if m == "pyw":
        return "{code:PyW|x}", f'""{{app}}\\{entry}""'
    if m == "html":
        return "{code:EdgeExe|x}", "--app={code:AppUrl|x}"
    if m == "jar":
        return spec["jarw"], f'-jar ""{{app}}\\{entry}""'
    if m == "electron":
        return "{app}\\" + entry.replace("/", "\\"), '""{app}""'
    return "{app}\\" + entry, ""


def _iss_text(spec: dict) -> str:
    m = spec["mode"]
    codes = ""
    if m == "pyw":
        codes += _CODE_PYW
    if m == "html":
        codes += _CODE_HTML
    if spec["path_add"]:
        codes += _CODE_PATH
    if spec["icon"]:
        icon_file = "app.ico"
    elif m in ("exe", "electron") and spec["entry"]:
        icon_file = spec["entry"].replace("/", "\\")
    else:
        icon_file = ""
    iconline = f"\nUninstallDisplayIcon={{app}}\\{icon_file}" if icon_file else ""
    head = (_HEAD.replace("@NAME@", spec["app"].replace("{", "{{").replace('"', ""))
            .replace("@VERSION@", spec["version"]).replace("@PUBLISHER@", PUBLISHER)
            .replace("@GUID@", str(uuid.uuid5(APP_NS, spec["slug"])).upper())
            .replace("@SLUG@", spec["slug"]).replace("@OUT@", str(spec["out"]))
            .replace("@CHANGESENV@", "yes" if spec["path_add"] else "no")
            .replace("@ICONLINE@", iconline))
    stage = str(spec["stage"])
    parts = [head]

    if m == "ps":
        files = [f'Source: "{stage}\\README.txt"; DestDir: "{{app}}"; Flags: ignoreversion']
        for mod in spec["modules"]:
            for root in ("PowerShell", "WindowsPowerShell"):
                files.append(f'Source: "{stage}\\{mod}\\*"; DestDir: "{{userdocs}}\\{root}\\Modules\\{mod}"; '
                             "Flags: ignoreversion recursesubdirs createallsubdirs")
    else:
        files = [f'Source: "{stage}\\*"; DestDir: "{{app}}"; Flags: ignoreversion recursesubdirs createallsubdirs']
    parts.append("\n[Files]\n" + "\n".join(files) + "\n")

    if spec["gui"]:
        target, params = _launch(spec)
        pa = f'; Parameters: "{params}"' if params else ""
        icon = f'; IconFilename: "{{app}}\\{icon_file}"' if icon_file else ""
        parts.append("\n[Tasks]\n"
                     'Name: "desktopicon"; Description: "Create a desktop shortcut"; '
                     'GroupDescription: "Shortcuts:"; Flags: unchecked\n')
        parts.append("\n[Icons]\n"
                     f'Name: "{{group}}\\{{#MyAppName}}"; Filename: "{target}"{pa}; WorkingDir: "{{app}}"{icon}\n'
                     'Name: "{group}\\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"\n'
                     f'Name: "{{autodesktop}}\\{{#MyAppName}}"; Filename: "{target}"{pa}; WorkingDir: "{{app}}"{icon}; Tasks: desktopicon\n')
        parts.append("\n[Run]\n"
                     f'Filename: "{target}"{pa}; WorkingDir: "{{app}}"; Description: "Launch {{#MyAppName}}"; '
                     "Flags: nowait postinstall skipifsilent\n")
    if codes:
        parts.append("\n[Code]" + codes)
    return "".join(parts)


# ---------------------------------------------------------------- entry point
def package(d, kind: str, name: str) -> Result:
    try:
        d = Path(d).resolve()
        if kind not in SUPPORTED:
            return Result(False, f"release packaging not supported for kind '{kind}'")
        rel = d / RELEASE
        stage_root = rel / "_stage"
        if stage_root.exists():
            shutil.rmtree(stage_root, ignore_errors=True)
        rel.mkdir(parents=True, exist_ok=True)
        app_name = name or _meta(d).get("name") or d.name
        slug = names(app_name)["__APP_SLUG__"]
        spec, err = _prepare(d, kind, app_name, stage_root / slug)
        if spec is None:
            return Result(False, f"release failed: {err}")

        stage = stage_root / slug
        zip_path = rel / f"{slug}-portable.zip"
        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(stage.rglob("*")):
                if f.is_file():
                    z.write(f, arcname=f"{slug}/{f.relative_to(stage).as_posix()}")

        iscc = _find_iscc() or _install_iscc()
        if not iscc:
            return Result(False, "release failed: Inno Setup 6 (ISCC.exe) not found and winget install failed",
                          artifacts=[str(zip_path)])
        iss = stage_root / f"{slug}.iss"
        iss.write_text(_iss_text(spec), encoding="utf-8")
        setup = rel / f"{slug}-setup.exe"
        if setup.exists():
            setup.unlink()
        rc, out = run([iscc, "/Q", str(iss)], cwd=stage_root, timeout=900)
        if rc != 0 or not setup.exists():
            return Result(False, f"release failed: ISCC rc {rc}; see log", log=tail(out),
                          artifacts=[str(zip_path)])
        return Result(True, f"release ok: {zip_path.name}, {setup.name}", log=tail(out),
                      artifacts=[str(zip_path), str(setup)],
                      details={"slug": slug, "kind": kind, "iss": str(iss), "entry": spec["entry"],
                               "mode": spec["mode"], "gui": spec["gui"], "path_add": spec["path_add"],
                               "modules": spec["modules"]})
    except Exception as e:  # noqa: BLE001
        return Result(False, f"release failed: {e!r}")
