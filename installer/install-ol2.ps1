<#
  install-ol2.ps1 - one-shot installer for the "ol2" lane: the same direct local Claude Code lane as "ol",
  pinned to the best NON-uncensored model for a 16 GB GPU: gpt-oss:20b (OpenAI open model, MXFP4 ~13 GB,
  fits fully in VRAM -> ~175-178 tok/s on an RTX 5080, strong native tool calling).

  What it does (IDEMPOTENT + FAST - a re-run on an installed box is a no-op in seconds):
    1. ensures the base ol stack via install.ps1 -SkipModel (Node, Ollama, Claude Code, llama.cpp, runtime
       files incl. ol2-llama.json + gpt-oss-harmony.jinja, profile wiring) - it does NOT pull the 20 GB
       uncensored huihui model;
    2. deploys ol2-llama.json + gpt-oss-harmony.jinja if missing (older base installs);
    3. pulls gpt-oss:20b (~13 GB) only if its manifest is missing.
  Works on Windows PowerShell 5.1 and PowerShell 7+.

  USAGE:
      irm https://raw.githubusercontent.com/Michaelunkai/ol-local-claude/master/installer/install-ol2.ps1 | iex
    or, from a clone:
      .\installer\install-ol2.ps1
      .\installer\install-ol2.ps1 -Root 'D:\ai'   # custom install root (passed to install.ps1, paths rewritten)
      .\installer\install-ol2.ps1 -Force          # redeploy the ol2 files even if present
  Then run:  ol2            (or  ol2 -p 'task')
#>
[CmdletBinding()]
param(
  [string]$Root,
  [switch]$Force,
  [switch]$SkipDeps
)
$ErrorActionPreference = 'Stop'
$REPO = 'Michaelunkai/ol-local-claude'
$RAW = "https://raw.githubusercontent.com/$REPO/master"
$INSTALL_CMD = "irm $RAW/installer/install-ol2.ps1 | iex"
$MODEL = 'gpt-oss:20b'
function Say($m, $c = 'Cyan') { Write-Host "[ol2-install] $m" -ForegroundColor $c }
function Die($m) { Write-Host "[ol2-install] ERROR: $m" -ForegroundColor Red; exit 1 }
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch {}

if (-not $Root) { $Root = if (Test-Path 'F:\') { 'F:\backup' } else { 'C:\ai-ol' } }
$Root = $Root.TrimEnd('\')
$ToolsDir = Join-Path $Root 'AI\aireb-tools'
$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { $null }

# ---- 1. base stack (install.ps1 is itself a fast no-op when everything is present) ----
$base = if ($scriptDir -and (Test-Path (Join-Path $scriptDir 'install.ps1'))) { Join-Path $scriptDir 'install.ps1' } else { $null }
if (-not $base) {
  $base = Join-Path ([IO.Path]::GetTempPath()) ('ol-install-' + [guid]::NewGuid().ToString('N') + '.ps1')
  $wc = New-Object Net.WebClient; $wc.Encoding = [Text.Encoding]::UTF8
  [IO.File]::WriteAllText($base, $wc.DownloadString("$RAW/installer/install.ps1"), (New-Object Text.UTF8Encoding $true))
}
Say 'checking the base ol stack (install.ps1 -SkipModel)...'
$bargs = @{ Root = $Root; SkipModel = $true; NoSmokeTest = $true }
if ($SkipDeps) { $bargs.SkipDeps = $true }
& $base @bargs

# ---- 2. ol2 runtime files (engine args + harmony chat template) ----
$changed = $false
$rewrite = ($Root -ne 'F:\backup'); $fwdRoot = $Root -replace '\\', '/'
foreach ($f in @('ol2-llama.json', 'gpt-oss-harmony.jinja')) {
  $dest = Join-Path $ToolsDir $f
  if ((Test-Path $dest) -and -not $Force) { continue }
  $src = if ($scriptDir) { Join-Path (Split-Path -Parent $scriptDir) ('runtime\' + $f) } else { $null }
  if ($src -and (Test-Path $src)) { $text = [IO.File]::ReadAllText($src) }
  else { $wc = New-Object Net.WebClient; $wc.Encoding = [Text.Encoding]::UTF8; $text = $wc.DownloadString("$RAW/runtime/$f") }
  if ($rewrite) { $text = $text.Replace('F:/backup', $fwdRoot).Replace('F:\backup', $Root) }
  New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
  [IO.File]::WriteAllText($dest, $text, (New-Object Text.UTF8Encoding $false))
  Say "deployed $f"; $changed = $true
}

# ---- 3. the gpt-oss:20b model (manifest check = no daemon needed when present) ----
$store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if (-not $store) { $store = Join-Path $Root 'windowsapps\installed\ollama\models' }
$manifest = Join-Path $store 'manifests\registry.ollama.ai\library\gpt-oss\20b'
if (Test-Path $manifest) { Say "$MODEL already pulled - skip." }
else {
  $ollamaExe = [Environment]::GetEnvironmentVariable('OL_OLLAMA_EXE', 'User')
  if (-not $ollamaExe -or -not (Test-Path $ollamaExe)) { $ollamaExe = (Get-Command ollama -ErrorAction SilentlyContinue).Source }
  if (-not $ollamaExe) { Die 'ollama not found - run install.ps1 first.' }
  $env:OLLAMA_MODELS = $store
  $up = $false; try { $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 2; $up = $true } catch {}
  if (-not $up) { Start-Process -WindowStyle Hidden -FilePath $ollamaExe -ArgumentList 'serve'; for ($i = 0; $i -lt 40 -and -not $up; $i++) { Start-Sleep -Milliseconds 500; try { $null = Invoke-RestMethod 'http://127.0.0.1:11434/api/version' -TimeoutSec 2; $up = $true } catch {} } }
  Say "pulling $MODEL (~13 GB)..."; & $ollamaExe pull $MODEL
  if ($LASTEXITCODE -ne 0 -or -not (Test-Path $manifest)) { Die "pull of $MODEL failed." }
  $changed = $true
}

if ($changed) { Say 'ol2 installed.' 'Green' } else { Say 'ol2 already installed - nothing to do.' 'Green' }
Say 'Run the lane:        ol2' 'Green'
Say "Re-run installer:    $INSTALL_CMD" 'Green'
