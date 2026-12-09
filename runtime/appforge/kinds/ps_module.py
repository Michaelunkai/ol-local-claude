"""ps-module: PowerShell script module (psd1 + psm1 + Public/Private functions + Pester 5 tests).

Targets Windows PowerShell 5.1 AND PowerShell 7 (pwsh). Every gate runs in both engines.
Installs to Documents/PowerShell/Modules and Documents/WindowsPowerShell/Modules.
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from common import (Result, run, substitute_tree, names, TEMPLATES, evidence_dir, tail,
                    which, SKIP_DIRS)

KIND = "ps-module"
DESCRIPTION = "PowerShell module (psd1/psm1, advanced functions, Pester 5 tests) for Windows PowerShell 5.1 and pwsh 7"
LANGUAGES = ["powershell"]
GUIDE = """ps-module playbook (PowerShell module, runs on Windows PowerShell 5.1 AND pwsh 7)
Layout (created by appforge new):
  <Name>/<Name>.psd1      manifest: ModuleVersion, FunctionsToExport = @('Verb-Noun', ...)
  <Name>/<Name>.psm1      loader, do not edit (dot-sources Private/ and Public/)
  <Name>/Public/Verb-Noun.ps1   one exported advanced function per file, file name = function name
  <Name>/Private/*.ps1    internal helpers (not exported)
  tests/<Name>.Tests.ps1  Pester 5 tests (one Describe per public function)
Add a command: 1) create Public/Verb-Noun.ps1  2) add 'Verb-Noun' to FunctionsToExport in the psd1
  3) add a Describe block to tests/<Name>.Tests.ps1  4) appforge verify.
RULES (both engines must accept the code):
- Approved verbs only (Get-Verb lists them): Get, Set, New, Remove, Measure, Export, ConvertTo ...
- Syntax for PowerShell 5.1: NO `&&`, `||`, ternary `a ? b : c`, `??`, `?.`, `Join-Path -AdditionalChildPath`,
  `ConvertFrom-Json -AsHashtable`. Use if/else, `$(...)` sub-expressions, plain @{} hashtables.
- Every public function: [CmdletBinding()], typed param() with [Parameter(Mandatory)], [ValidateScript] or
  [ValidateRange] for inputs, comment-based help (.SYNOPSIS .DESCRIPTION .PARAMETER .EXAMPLE), and
  output objects ([pscustomobject]) not Write-Host text.
- Destructive commands (delete, overwrite, stop, change): [CmdletBinding(SupportsShouldProcess=$true)] and
  wrap the action in `if ($PSCmdlet.ShouldProcess($target, 'action'))`. Test -WhatIf does nothing.
- Use Write-Output / return objects. Never Write-Host for results. Never hard-code user paths.
- Smoke runs the FIRST name in FunctionsToExport with -Path <module folder>: keep that function read-only.
- Tests: one It per behaviour, real temp folders (GetTempPath + guid) cleaned in AfterAll. 0 tests = FAIL.
  Pester 5 syntax: BeforeAll/BeforeEach, Describe, It, Should -Be / -Throw / -BeTrue (use -Be $true).
- Module names: letters/digits only in the folder name (it becomes the Import-Module name).
Verify uses Parser::ParseFile on every .ps1/.psm1/.psd1 in both engines + Test-ModuleManifest + Pester.
PSScriptAnalyzer warnings are advice only.
"""

PWSH_FALLBACK = r"C:\Program Files\PowerShell\7\pwsh.exe"
WINPS = r"C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe"
PS_FLAGS = ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass"]

PARSE_CHECK = r"""param([Parameter(Mandatory=$true)][string]$Root, [Parameter(Mandatory=$true)][string]$Manifest)
$ErrorActionPreference = 'Stop'
$bad = 0
$files = @(Get-ChildItem -LiteralPath $Root -Recurse -File -Include *.ps1,*.psm1,*.psd1 | Where-Object { $_.FullName -notlike '*\.appforge\*' })
foreach ($f in $files) {
    $tokens = $null
    $errors = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errors)
    foreach ($e in @($errors)) {
        $bad++
        Write-Output ('FAIL {0}:{1}: {2}' -f $f.FullName, $e.Extent.StartLineNumber, $e.Message)
    }
}
Write-Output ('PARSED {0} files in {1}, {2} parse error(s)' -f $files.Count, $PSVersionTable.PSEdition, $bad)
try {
    $null = Test-ModuleManifest -Path $Manifest -ErrorAction Stop
    Write-Output ('MANIFEST OK ' + $Manifest)
} catch {
    $bad++
    Write-Output ('FAIL manifest {0}: {1}' -f $Manifest, $_.Exception.Message)
}
if ($bad -gt 0) { exit 1 }
exit 0
"""

ANALYZE = r"""param([Parameter(Mandatory=$true)][string]$Root)
if (-not (Get-Module -ListAvailable -Name PSScriptAnalyzer)) { Write-Output 'ANALYZER skipped: PSScriptAnalyzer not installed'; exit 0 }
Import-Module PSScriptAnalyzer
$found = @(Invoke-ScriptAnalyzer -Path $Root -Recurse -Severity Warning,Error)
Write-Output ('ANALYZER {0} finding(s)' -f $found.Count)
$found | Select-Object -First 30 | ForEach-Object { Write-Output ('  {0} {1}:{2} {3}' -f $_.Severity, (Split-Path -Leaf $_.ScriptPath), $_.Line, $_.Message) }
exit 0
"""

RUN_TESTS = r"""param([Parameter(Mandatory=$true)][string]$TestsDir)
$ErrorActionPreference = 'Stop'
if (-not (Get-Module -ListAvailable -Name Pester | Where-Object { $_.Version -ge [version]'5.0' })) {
    Install-Module -Name Pester -MinimumVersion 5.0 -Scope CurrentUser -Force -SkipPublisherCheck
}
Import-Module Pester -MinimumVersion 5.0 -Force
$r = Invoke-Pester -Path $TestsDir -CI -PassThru
Write-Output ('PESTER passed={0} failed={1} total={2} engine={3}' -f $r.PassedCount, $r.FailedCount, $r.TotalCount, $PSVersionTable.PSEdition)
if ($r.FailedCount -gt 0) { exit 1 }
exit 0
"""

SMOKE = r"""param([Parameter(Mandatory=$true)][string]$Manifest, [Parameter(Mandatory=$true)][string]$ModDir)
$ErrorActionPreference = 'Stop'
$name = [System.IO.Path]::GetFileNameWithoutExtension($Manifest)
Import-Module -Name $Manifest -Force
$data = & ([scriptblock]::Create([System.IO.File]::ReadAllText($Manifest)))
$fn = @($data.FunctionsToExport)[0]
if (-not $fn) { throw 'FunctionsToExport is empty' }
Write-Output ('=== Get-Help ' + $fn + ' ===')
Get-Help -Name $fn | Out-String -Width 200 | Write-Output
Write-Output ('=== ' + $fn + ' -Path ' + $ModDir + ' ===')
& $fn -Path $ModDir | Format-List | Out-String -Width 200 | Write-Output
Write-Output ('OK module ' + $name + ' loaded in ' + $PSVersionTable.PSEdition)
"""

POST = ("$ErrorActionPreference='Stop'; Import-Module {name}; "
        "Write-Output ('=== installed module: ' + (Get-Module {name}).ModuleBase); "
        "$data=& ([scriptblock]::Create([System.IO.File]::ReadAllText('{psd1}'))); "
        "$fn=@($data.FunctionsToExport)[0]; "
        "Write-Output ('=== Get-Help ' + $fn + ' ==='); Get-Help -Name $fn | Out-String -Width 200 | Write-Output; "
        "Write-Output ('=== ' + $fn + ' -Path ' + '{moddir}' + ' ==='); "
        "& $fn -Path '{moddir}' | Format-List | Out-String -Width 200 | Write-Output; "
        "Write-Output ('OK installed ' + {name_q} + ' in ' + $PSVersionTable.PSEdition)")


def _manifest(d: Path) -> Path | None:
    d = Path(d)
    if not d.is_dir():
        return None
    cands = [p for p in d.rglob("*.psd1") if not any(x in SKIP_DIRS for x in p.relative_to(d).parts[:-1])
             and "tests" not in p.relative_to(d).parts[:-1]]
    cands.sort(key=lambda p: (p.stem != p.parent.name, len(p.parts)))
    return cands[0] if cands else None


def _info(d: Path) -> dict | None:
    m = _manifest(d)
    if not m:
        return None
    text = m.read_text(encoding="utf-8-sig", errors="replace")
    v = re.search(r"ModuleVersion\s*=\s*'([^']+)'", text)
    return {"manifest": m, "module_dir": m.parent, "name": m.stem,
            "version": v.group(1) if v else "0.0.1"}


def _pwsh() -> str | None:
    return which("pwsh") or (PWSH_FALLBACK if Path(PWSH_FALLBACK).exists() else None)


def _engines() -> list:
    out = []
    p = _pwsh()
    if p:
        out.append(("pwsh7", p))
    if Path(WINPS).exists():
        out.append(("winps5.1", WINPS))
    return out


def _ps(exe: str, args: list, cwd, timeout: int = 900):
    return run([exe] + PS_FLAGS + args, cwd=cwd, timeout=timeout)


def _write(d: Path, name: str, text: str) -> Path:
    p = evidence_dir(d) / name
    p.write_text(text, encoding="utf-8")
    return p


def _documents() -> Path:
    exe = _pwsh()
    if exe:
        rc, out = run([exe, "-NoProfile", "-Command", "[Environment]::GetFolderPath('MyDocuments')"], timeout=60)
        lines = [x for x in out.strip().splitlines() if x.strip()]
        if rc == 0 and lines:
            return Path(lines[-1].strip())
    return Path.home() / "Documents"


def _targets(info: dict) -> list:
    docs = _documents()
    return [docs / "PowerShell" / "Modules" / info["name"] / info["version"],
            docs / "WindowsPowerShell" / "Modules" / info["name"] / info["version"]]


def detect(d: Path) -> int:
    return 80 if _manifest(Path(d)) else 0


def scaffold(name: str, d: Path, opts: dict) -> Result:
    try:
        mapping = names(name)
        d = Path(d)
        written = substitute_tree(TEMPLATES / KIND, d, mapping)
        # substitute_tree does not rewrite .psd1/.psm1 text (not in TEXT_EXT); do it here.
        for f in d.rglob("*"):
            if f.is_file() and f.suffix.lower() in (".psd1", ".psm1"):
                txt = f.read_text(encoding="utf-8")
                for k, v in mapping.items():
                    txt = txt.replace(k, v)
                f.write_text(txt, encoding="utf-8-sig", newline="")
    except Exception as e:  # noqa: BLE001
        return Result(False, f"scaffold failed: {e!r}", tail(repr(e)))
    return Result(True, f"ps-module created ({len(written)} files): {mapping['__APP_CLASS__']}/"
                        f"{mapping['__APP_CLASS__']}.psd1")


def build(d: Path, opts: dict) -> Result:
    d = Path(d)
    info = _info(d)
    if not info:
        return Result(False, "no module manifest (.psd1) found: need <Name>/<Name>.psd1 and <Name>/<Name>.psm1")
    engines = _engines()
    if len(engines) < 2:
        return Result(False, "need BOTH pwsh 7 and Windows PowerShell 5.1 installed to verify a ps-module",
                      details={"engines": [e[0] for e in engines]})
    checker = _write(d, "parse_check.ps1", PARSE_CHECK)
    logs, ok = [], True
    for label, exe in engines:
        rc, out = _ps(exe, ["-File", str(checker), "-Root", str(info["module_dir"]),
                            "-Manifest", str(info["manifest"])], cwd=d, timeout=300)
        logs.append(f"[{label}] exit {rc}\n{out.strip()}")
        ok = ok and rc == 0
    text = "\n".join(logs)
    if not ok:
        return Result(False, "parse or manifest errors in the module (file:line in the log) - fix them and verify again",
                      tail(text))
    rc, aout = _ps(engines[0][1], ["-File", str(_write(d, "analyze.ps1", ANALYZE)),
                                   "-Root", str(info["module_dir"])], cwd=d, timeout=600)
    warn = aout.strip().splitlines()[0] if aout.strip() else "ANALYZER no output"
    return Result(True, f"parsed {info['name']} in both engines, manifest OK; {warn} (advice only)",
                  tail(text + "\n" + aout), artifacts=[info["module_dir"]])


def test(d: Path, opts: dict) -> Result:
    d = Path(d)
    tests = d / "tests"
    if not tests.is_dir() or not any(tests.glob("*.Tests.ps1")):
        return Result(False, "0 tests ran: write tests/<Name>.Tests.ps1 with a Describe block per public function, "
                             "then verify again", details={"tests": 0})
    engines = _engines()
    if len(engines) < 2:
        return Result(False, "need BOTH pwsh 7 and Windows PowerShell 5.1 to run the tests",
                      details={"tests": 0})
    runner = _write(d, "run_tests.ps1", RUN_TESTS)
    counts, logs, ok = {}, [], True
    for label, exe in engines:
        rc, out = _ps(exe, ["-File", str(runner), "-TestsDir", str(tests)], cwd=evidence_dir(d), timeout=900)
        logs.append(f"[{label}] exit {rc}\n{out.strip()}")
        m = re.search(r"PESTER passed=(\d+) failed=(\d+) total=(\d+)", out)
        if not m:
            ok = False
            continue
        passed, failed, total = (int(x) for x in m.groups())
        counts[label] = total
        if rc != 0 or failed > 0 or total == 0 or passed == 0:
            ok = False
    n = min(counts.values()) if counts else 0
    text = "\n".join(logs)
    if not ok or len(counts) < len(engines):
        return Result(False, "Pester tests failed or did not run in both engines: read the failing It names in the log",
                      tail(text), details={"tests": n})
    return Result(True, f"{n} Pester tests passed in both engines", tail(text), details={"tests": n})


def smoke(d: Path, opts: dict, build_res: Result) -> Result:
    d = Path(d)
    info = _info(d)
    if not info:
        return Result(False, "smoke: no module manifest found")
    engines = _engines()
    if len(engines) < 2:
        return Result(False, "need BOTH pwsh 7 and Windows PowerShell 5.1 to smoke-test", details={"stdout": ""})
    script = _write(d, "smoke.ps1", SMOKE)
    parts, ok = [], True
    for label, exe in engines:
        rc, out = _ps(exe, ["-File", str(script), "-Manifest", str(info["manifest"]),
                            "-ModDir", str(info["module_dir"])], cwd=d, timeout=300)
        parts.append(f"[{label}] exit {rc}\n{out.strip()}")
        ok = ok and rc == 0 and "OK module" in out and "SYNOPSIS" in out
    text = "\n".join(parts)
    if not ok:
        return Result(False, "smoke failed: the module did not load or printed no help/output in an engine "
                             "(see log)", tail(text), details={"stdout": text})
    return Result(True, f"module {info['name']} loaded and ran in both engines", tail(text),
                  details={"stdout": text})


def install(d: Path, opts: dict, build_res: Result) -> Result:
    info = _info(Path(d))
    if not info:
        return Result(False, "install: no module manifest found")
    targets = _targets(info)
    done = []
    try:
        for t in targets:
            if t.exists():
                shutil.rmtree(t)
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(info["module_dir"], t,
                            ignore=shutil.ignore_patterns(*SKIP_DIRS, "tests", "*.Tests.ps1"))
            done.append(str(t))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"copy to module folder failed: {e!r}", details={"targets": done})
    missing = [t for t in targets if not (t / info["manifest"].name).exists()]
    if missing:
        return Result(False, f"install incomplete, manifest missing in {missing}")
    return Result(True, f"installed {info['name']} {info['version']} to {len(targets)} module folders",
                  "\n".join(done), artifacts=[Path(t) for t in targets],
                  details={"name": info["name"], "version": info["version"], "targets": done})


def post_install(d: Path, opts: dict) -> Result:
    d = Path(d)
    info = _info(d)
    if not info:
        return Result(False, "post_install: no module manifest found")
    engines = _engines()
    if len(engines) < 2:
        return Result(False, "need BOTH engines for post-install checks", details={"stdout": ""})
    targets = _targets(info)  # [PowerShell 7 copy, Windows PowerShell 5.1 copy]
    parts, ok = [], True
    for i, (label, exe) in enumerate(engines):
        target = targets[0] if label.startswith("pwsh") else targets[1]
        cmd = POST.format(name=info["name"], name_q="'" + info["name"] + "'",
                          psd1=str(target / info["manifest"].name), moddir=str(target))
        rc, out = run([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                      cwd=d, timeout=300)
        parts.append(f"[{label}] exit {rc}\n{out.strip()}")
        ok = ok and rc == 0 and "OK installed" in out and "SYNOPSIS" in out
    text = "\n".join(parts)
    if not ok:
        return Result(False, "installed module failed in a fresh process (see log)", tail(text),
                      details={"stdout": text})
    return Result(True, f"installed {info['name']} works in both fresh engines", tail(text),
                  details={"stdout": text})


def rollback(d: Path, opts: dict) -> Result:
    info = _info(Path(d))
    if not info:
        return Result(True, "rollback: nothing to remove (no manifest)")
    removed, left = [], []
    for t in _targets(info):
        if t.exists():
            shutil.rmtree(t, ignore_errors=True)
            removed.append(str(t))
        if t.exists():
            left.append(str(t))
        p = t.parent
        if p.exists() and not any(p.iterdir()):
            p.rmdir()
    if left:
        return Result(False, f"rollback incomplete, still present: {left}", details={"removed": removed})
    return Result(True, f"removed {len(removed)} installed module folder(s)", details={"removed": removed})
