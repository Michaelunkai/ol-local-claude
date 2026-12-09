<#
  install.ps1 - complete one-shot installer for the "ol" local-model Claude Code lane.
  Rebuilds the ENTIRE setup on a Windows 11 machine - even a freshly formatted one - and SKIPS anything
  already installed. IDEMPOTENT + FAST: it first detects what is missing WITHOUT elevating; if nothing is
  missing it prints status and returns to the shell in a second or two (no UAC, no re-download, no smoke test).
  Only when something is actually missing does it elevate and install just that, showing real-time progress.

  Self-contained: binaries (llama.cpp CUDA build + vision mmproj) come from this repo's GitHub Release;
  the 20.2 GB model comes from the Ollama registry. Works on Windows PowerShell 5.1 and PowerShell 7+.

  USAGE  (just run it - it self-elevates only if it has real work to do):
      irm https://raw.githubusercontent.com/Michaelunkai/ol-local-claude/master/installer/install.ps1 | iex
    or, from a clone:
      .\installer\install.ps1
      .\installer\install.ps1 -Root 'D:\ai'          # custom install root (all paths rewritten)
      .\installer\install.ps1 -TavilyKey 'tvly-...'  # preload web-search key (optional)
      .\installer\install.ps1 -Force                 # redeploy runtime files + run smoke test even if present
      .\installer\install.ps1 -SkipModel             # everything except the 20 GB pull
      .\installer\install.ps1 -NoSmokeTest           # never run the end-to-end verification run

  The only true prerequisite a script cannot create: an NVIDIA GPU (16 GB VRAM class for full speed).
  Everything else - driver (best effort), Node, Ollama, Claude Code, llama.cpp, the model - is installed here.
#>
[CmdletBinding()]
param(
  [string]$Root,
  [string]$TavilyKey,
  [switch]$Force,
  [switch]$SkipModel,
  [switch]$SkipDeps,
  [switch]$NoSmokeTest
)
$ErrorActionPreference = 'Stop'
$REPO = 'Michaelunkai/ol-local-claude'
$ASSETS = "https://github.com/$REPO/releases/download/assets-v1"
$RAW = "https://raw.githubusercontent.com/$REPO/master"
$INSTALL_CMD = "irm $RAW/installer/install.ps1 | iex"
function Say($m, $c = 'Cyan') { Write-Host "[ol-install] $m" -ForegroundColor $c }
function Warn($m) { Write-Host "[ol-install] $m" -ForegroundColor Yellow }
function Die($m) { Write-Host "[ol-install] ERROR: $m" -ForegroundColor Red; exit 1 }
function Have($exe) { return [bool](Get-Command $exe -ErrorAction SilentlyContinue) }
function Refresh-Path { $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User') }
$CurlExe = Join-Path $env:SystemRoot 'System32\curl.exe'
# Dl: real-time progress. curl.exe (ships with Win10 1803+/Win11) draws a live progress bar; IWR is the fallback.
function Dl($url, $out) {
  if (Test-Path $CurlExe) {
    for ($i = 0; $i -lt 3; $i++) { & $CurlExe -L --fail --progress-bar -o $out $url; if ($LASTEXITCODE -eq 0 -and (Test-Path $out)) { return $true }; Start-Sleep 2 }
  }
  $pp = $ProgressPreference; $ProgressPreference = 'Continue'
  try { for ($i = 0; $i -lt 3; $i++) { try { Invoke-WebRequest $url -OutFile $out; return $true } catch { Start-Sleep 2 } } }
  finally { $ProgressPreference = $pp }
  return $false
}

# ---- resolve the install layout (no admin needed) ------------------------------
if (-not $Root) { $Root = if (Test-Path 'F:\') { 'F:\backup' } else { 'C:\ai-ol' } }
$Root      = $Root.TrimEnd('\')
$ToolsDir  = Join-Path $Root 'AI\aireb-tools'
$LaneDir   = Join-Path $Root 'AI\AI-Rebuild'
$LlamaDir  = Join-Path $Root 'windowsapps\installed\llama.cpp'
$OllamaDir = Join-Path $Root 'windowsapps\installed\ollama'
$CredDir   = Join-Path $Root 'windowsapps\credentials'
$ModelsDir = Join-Path $OllamaDir 'models'
$LlamaBuild = Join-Path $LlamaDir 'b12962'
$LlamaServer = Join-Path $LlamaBuild 'llama-server.exe'
$mmproj = Join-Path $LlamaDir 'models\qwen3.6-35b-a3b-mmproj-F16.gguf'
$laneFile = Join-Path $LaneDir 'aireb-lanes.ps1'
$runtimeFiles = @('ol-shim.cjs','ol-shim-guard.cjs','ol-statusline.mjs','ol-llama.json','ol-local-settings.json','ol-settings.json','ol-mcp.json','websearch-mcp.mjs','aireb-search.cjs','aireb-search-daemon.cjs','ol2-llama.json','gpt-oss-harmony.jinja','aireb-lanes.ps1','ol-reaper.ps1','ol.cmd','ol.ps1','ol-stats.cjs','ol-stats.cmd','ol-appgate.cjs')
$BinDir = Join-Path $env:USERPROFILE '.local\bin'
function Get-RtDest($f) { if (@('aireb-lanes.ps1','ol-reaper.ps1') -contains $f) { Join-Path $LaneDir $f } elseif (@('ol.cmd','ol.ps1') -contains $f) { Join-Path $BinDir $f } else { Join-Path $ToolsDir $f } }
$profilePath = $PROFILE.CurrentUserAllHosts
# the lane may already be wired in ANY of the user's profile files (this repo's installs use AllHosts, but an
# existing box can wire it from Microsoft.PowerShell_profile.ps1 etc.). Treat wired-anywhere as done so a re-run is a no-op.
$profileCandidates = @($PROFILE.CurrentUserAllHosts, $PROFILE.CurrentUserCurrentHost)
try { $docs = [Environment]::GetFolderPath('MyDocuments'); if ($docs) { foreach ($sub in @('PowerShell\profile.ps1','PowerShell\Microsoft.PowerShell_profile.ps1','WindowsPowerShell\profile.ps1','WindowsPowerShell\Microsoft.PowerShell_profile.ps1')) { $profileCandidates += (Join-Path $docs $sub) } } } catch {}
$profileCandidates = $profileCandidates | Select-Object -Unique
function Test-LaneWired { foreach ($pc in $profileCandidates) { if ((Test-Path $pc) -and (Select-String -LiteralPath $pc -SimpleMatch 'aireb-lanes.ps1' -Quiet -ErrorAction SilentlyContinue)) { return $true } } return $false }

# ---- DETECT what is missing (fast, unelevated) ---------------------------------
$missing = New-Object System.Collections.Generic.List[string]
if (-not $SkipDeps) {
  if (-not (Have node))   { [void]$missing.Add('Node.js') }
  if (-not (Have ollama)) { [void]$missing.Add('Ollama') }
  if (-not (Have claude)) { [void]$missing.Add('Claude Code') }
}
if (-not (Test-Path $LlamaServer)) { [void]$missing.Add('llama.cpp build') }
if (-not (Test-Path $mmproj))      { [void]$missing.Add('vision mmproj') }
$runtimeMissing = @($runtimeFiles | Where-Object { $f = $_; $dest = Get-RtDest $f; -not (Test-Path $dest) })
if ($runtimeMissing.Count -gt 0) { [void]$missing.Add("runtime files ($($runtimeMissing.Count))") }
$appMissing = (-not (Test-Path (Join-Path $ToolsDir 'appforge\appforge.py'))) -or (-not (Test-Path (Join-Path $BinDir 'appforge.cmd'))) -or (-not (Test-Path (Join-Path $BinDir 'appforge')))
if ($appMissing) { [void]$missing.Add('appforge toolkit') }
$modelPresent = $false
if (Have ollama) { try { if (& ollama list 2>$null | Select-String 'huihui-qwen3.6-35b-a3b') { $modelPresent = $true } } catch {} }
if (-not $SkipModel -and -not $modelPresent) { [void]$missing.Add('model (20.2 GB)') }
if (-not (Test-LaneWired)) { [void]$missing.Add('profile wiring') }

# ---- FAST PATH: nothing missing -> return to shell immediately -----------------
if ($missing.Count -eq 0 -and -not $Force) {
  Say "everything already installed at $Root - nothing to do." 'Green'
  Say "Run the lane:        ol" 'Green'
  Say "Re-run installer:    $INSTALL_CMD" 'Green'
  return
}
Say ("need to install: " + ($missing -join ', ')) 'Yellow'

# ---- elevate to Administrator only now (real work to do) -----------------------
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Say 'elevating to Administrator...'
  $self = $PSCommandPath
  if (-not $self -or -not (Test-Path $self)) {   # running from `irm | iex`: no file on disk -> stage one
    $self = Join-Path $env:TEMP 'ol-install.ps1'
    try { (New-Object Net.WebClient).DownloadString("$RAW/installer/install.ps1") | Set-Content -LiteralPath $self -Encoding UTF8 } catch { Die "cannot stage installer for elevation: $($_.Exception.Message)" }
  }
  $argline = @('-NoProfile','-ExecutionPolicy','Bypass','-File', "`"$self`"")
  foreach ($k in $PSBoundParameters.Keys) { $v = $PSBoundParameters[$k]; if ($v -is [switch]) { if ($v) { $argline += "-$k" } } else { $argline += "-$k"; $argline += "`"$v`"" } }
  if (-not $PSBoundParameters.ContainsKey('Root')) { $argline += '-Root'; $argline += "`"$Root`"" }   # pin resolved root across elevation
  Start-Process powershell -Verb RunAs -ArgumentList $argline
  return
}

$changed = $false
Say "install root: $Root"
foreach ($d in @($ToolsDir,$LaneDir,$LlamaDir,$OllamaDir,$CredDir,$ModelsDir,$LlamaBuild,(Join-Path $ToolsDir 'ol-sessions'),(Join-Path $CredDir 'Tavily'),(Join-Path $LlamaDir 'models'))) { New-Item -ItemType Directory -Force -Path $d | Out-Null }

# ---- GPU + driver ---------------------------------------------------------------
if (Have nvidia-smi) { Say ("GPU: " + ((& nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader) -join '; ')) 'Green' }
else {
  $gpu = Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match 'NVIDIA' }
  if ($gpu) {
    Warn "NVIDIA GPU present ($($gpu.Name)) but driver/nvidia-smi missing - installing driver (best effort)..."
    if (Have winget) { try { winget install -e --id Nvidia.GeForceExperience --accept-source-agreements --accept-package-agreements --silent } catch {} }
    if (-not (Have nvidia-smi)) { Warn 'Driver not confirmed. If GPU runs slow, install the latest NVIDIA driver from nvidia.com and re-run.' }
  } else { Warn 'No NVIDIA GPU detected. The model will run CPU-ONLY and slow (no script can add GPU hardware).' }
}

# ---- winget bootstrap -----------------------------------------------------------
if (-not (Have winget) -and -not $SkipDeps -and (($missing -join ',') -match 'Node|Ollama')) {
  Warn 'winget (App Installer) missing - installing it...'
  try { $b = Join-Path $env:TEMP 'appinst.msixbundle'; if (Dl 'https://aka.ms/getwinget' $b) { Add-AppxPackage -Path $b; Refresh-Path } } catch { Warn 'winget install failed; falling back to direct downloads.' }
}

# ---- deps: Node, Ollama, Claude Code (skip if present) --------------------------
if (-not $SkipDeps) {
  if (-not (Have node)) { Say 'installing Node.js LTS...'; $changed = $true
    if (Have winget) { winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements --silent }
    else { $n = Join-Path $env:TEMP 'node.msi'; if (Dl 'https://nodejs.org/dist/v22.11.0/node-v22.11.0-x64.msi' $n) { Start-Process msiexec -ArgumentList "/i `"$n`" /qn" -Wait } }
    Refresh-Path
  } else { Say "Node present ($(node --version)) - skip." }
  if (-not (Have node)) { Die 'Node.js not on PATH - open a new terminal and re-run.' }

  if (-not (Have ollama)) { Say 'installing Ollama...'; $changed = $true
    if (Have winget) { winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements --silent }
    else { $o = Join-Path $env:TEMP 'OllamaSetup.exe'; if (Dl 'https://ollama.com/download/OllamaSetup.exe' $o) { Start-Process $o -ArgumentList '/VERYSILENT' -Wait } }
    Refresh-Path
  } else { Say 'Ollama present - skip.' }

  if (-not (Have claude)) { Say 'installing Claude Code CLI...'; $changed = $true; npm install -g @anthropic-ai/claude-code 2>&1 | Out-Null; Refresh-Path }
  else { Say 'Claude Code present - skip.' }
  if (-not (Have claude)) { Warn 'claude not on PATH yet - a new terminal may be needed.' }
} else { Say 'skipping dependency install (-SkipDeps)' }

# ---- llama.cpp build (from this repo's Release; upstream fallback) --------------
if (-not (Test-Path $LlamaServer)) {
  Say 'downloading llama.cpp b12962 CUDA build...'; $changed = $true
  $zip = Join-Path $env:TEMP 'llama-b12962-cuda.zip'
  if (Dl "$ASSETS/llama-b12962-cuda.zip" $zip) { Expand-Archive -Path $zip -DestinationPath $LlamaBuild -Force; Say 'llama.cpp build installed.' }
  else {
    Warn 'release asset unavailable - trying upstream ggml-org/llama.cpp...'
    try {
      $rel = Invoke-RestMethod 'https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/b12962' -Headers @{ 'User-Agent'='ol-install' }
      foreach ($pat in @('bin-win-cuda-13','bin-win-cuda')) {
        $a = $rel.assets | Where-Object { $_.name -match $pat -and $_.name -match 'x64' } | Select-Object -First 1
        $c = $rel.assets | Where-Object { $_.name -match 'cudart' } | Select-Object -First 1
        if ($a) { $z = Join-Path $env:TEMP $a.name; Dl $a.browser_download_url $z | Out-Null; Expand-Archive $z $LlamaBuild -Force
                  if ($c) { $zc = Join-Path $env:TEMP $c.name; Dl $c.browser_download_url $zc | Out-Null; Expand-Archive $zc $LlamaBuild -Force }; break }
      }
    } catch { Die "could not obtain llama.cpp build: $($_.Exception.Message)" }
  }
} else { Say 'llama.cpp build already present - skip.' }
if (-not (Test-Path $LlamaServer)) { Die 'llama-server.exe missing after download.' }

# ---- vision mmproj (from Release) ----------------------------------------------
if (-not (Test-Path $mmproj)) { Say 'downloading vision projector (mmproj, ~858 MB)...'; $changed = $true; if (-not (Dl "$ASSETS/qwen3.6-35b-a3b-mmproj-F16.gguf" $mmproj)) { Warn 'mmproj download failed - vision disabled; text still works.' } }
else { Say 'mmproj already present - skip.' }

# ---- deploy runtime files (only if missing, or -Force) --------------------------
if ($runtimeMissing.Count -gt 0 -or $Force) {
  Say 'deploying config/runtime files...'; $changed = $true
  $scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $PSCommandPath -ErrorAction SilentlyContinue }
  $localSrc = if ($scriptDir) { Join-Path (Split-Path -Parent $scriptDir) 'runtime' } else { $null }
  $rewrite = ($Root -ne 'F:\backup'); $fwdRoot = $Root -replace '\\','/'
  foreach ($f in $runtimeFiles) {
    $text = $null
    if ($localSrc -and (Test-Path (Join-Path $localSrc $f))) { $text = Get-Content (Join-Path $localSrc $f) -Raw }
    else { try { $text = (Invoke-WebRequest "$RAW/runtime/$f").Content } catch { Warn "could not fetch $f"; continue } }
    if ($rewrite) { $text = $text -replace [regex]::Escape('F:/backup'), $fwdRoot -replace [regex]::Escape('F:\backup'), $Root }
    $dest = Get-RtDest $f
    Set-Content -LiteralPath $dest -Value $text -NoNewline -Encoding UTF8
  }
} else { Say 'runtime files already present - skip.' }

# ---- deploy appforge toolkit + `appforge` shims (only if missing, or -Force) ----
# Source = repo runtime\appforge (needs a clone; irm|iex has no local tree -> skipped with a warning).
# .py/.cjs/.md get the same F:/backup -> root rewrite; other files (templates, jars) are copied byte-for-byte.
if ($appMissing -or $Force) {
  Say 'deploying appforge toolkit + shims...'; $changed = $true
  $appScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $PSCommandPath -ErrorAction SilentlyContinue }
  $appSrc = if ($appScriptDir) { Join-Path (Split-Path -Parent $appScriptDir) 'runtime\appforge' } else { $null }
  $appDest = Join-Path $ToolsDir 'appforge'
  if (-not $appSrc -or -not (Test-Path (Join-Path $appSrc 'appforge.py'))) { Warn 'appforge source not found (needs a clone with runtime\appforge) - toolkit not deployed.' }
  else {
    $utf8 = New-Object System.Text.UTF8Encoding $false
    $rwApp = ($Root -ne 'F:\backup'); $fwdApp = $Root -replace '\\','/'
    foreach ($sf in Get-ChildItem -LiteralPath $appSrc -Recurse -File -Force) {
      $rel = $sf.FullName.Substring($appSrc.Length).TrimStart('\')
      if ($rel -match '(^|\\)(state|__pycache__|\.appforge|_scratch)(\\|$)' -or $sf.Name -like '*.log') { continue }
      $out = Join-Path $appDest $rel
      New-Item -ItemType Directory -Force -Path (Split-Path -Parent $out) | Out-Null
      if (@('.py','.cjs','.md') -contains $sf.Extension) {
        $t = [IO.File]::ReadAllText($sf.FullName)
        if ($rwApp) { $t = $t -replace [regex]::Escape('F:/backup'), $fwdApp -replace [regex]::Escape('F:\backup'), $Root }
        [IO.File]::WriteAllText($out, $t, $utf8)
      } else { Copy-Item -LiteralPath $sf.FullName -Destination $out -Force }
    }
    Say 'appforge toolkit deployed.'
  }
  $appPy = ($appDest -replace '\\','/') + '/appforge.py'
  $cmdTxt = "@echo off`r`nrem appforge-shim (ool app toolkit)`r`npython `"$appPy`" %*`r`n"
  [IO.File]::WriteAllText((Join-Path $BinDir 'appforge.cmd'), $cmdTxt, [Text.Encoding]::ASCII)
  $shTxt = "#!/bin/sh`n" + 'exec python "' + $appPy + '" "$@"' + "`n"
  [IO.File]::WriteAllText((Join-Path $BinDir 'appforge'), $shTxt, $utf8)
  Say 'appforge shims written to ~\.local\bin (appforge.cmd, appforge).'
} else { Say 'appforge toolkit already present - skip.' }

# ---- point engines at real exe locations + persist env -------------------------
$ollamaExe = (Get-Command ollama -ErrorAction SilentlyContinue).Source; if (-not $ollamaExe) { $ollamaExe = Join-Path $OllamaDir 'ollama.exe' }
[Environment]::SetEnvironmentVariable('OL_OLLAMA_EXE', $ollamaExe, 'User')
[Environment]::SetEnvironmentVariable('OLLAMA_MODELS', $ModelsDir, 'User')
$env:OLLAMA_MODELS = $ModelsDir; $env:OL_OLLAMA_EXE = $ollamaExe

# ---- web-search key (optional; prompt at most once, never on the fast path) -----
$tavFile = Join-Path $CredDir 'Tavily\api.txt'
$tavSkip = Join-Path $CredDir 'Tavily\.no-key'
if (-not $TavilyKey -and -not (Test-Path $tavFile) -and -not (Test-Path $tavSkip) -and [Environment]::UserInteractive) {
  $TavilyKey = Read-Host 'Tavily API key for web search (optional - Enter to skip; search still works via Google/Brave/Bing)'
  if (-not $TavilyKey) { New-Item -ItemType File -Force -Path $tavSkip | Out-Null }
}
if ($TavilyKey) { Set-Content -LiteralPath $tavFile -Value $TavilyKey.Trim() -NoNewline -Encoding ASCII; Say 'web-search key saved.' }

# ---- pull the model (skip if present) ------------------------------------------
if (-not $SkipModel) {
  if (-not $modelPresent) { try { if (& $ollamaExe list 2>$null | Select-String 'huihui-qwen3.6-35b-a3b') { $modelPresent = $true } } catch {} }  # re-check now the daemon is reachable
  if ($modelPresent) { Say 'model already pulled - skip.' }
  else { Say 'pulling model huihui-qwen3.6-35b-a3b:q4_k (~20.2 GB)...'; $changed = $true; & $ollamaExe pull huihui-qwen3.6-35b-a3b:q4_k }
} else { Warn 'skipped model pull (-SkipModel).' }

# ---- wire the profile so `ol` exists -------------------------------------------
New-Item -ItemType Directory -Force -Path (Split-Path $profilePath) | Out-Null
if (-not (Test-Path $profilePath)) { New-Item -ItemType File -Path $profilePath | Out-Null }
if (-not (Test-LaneWired)) {
  Add-Content -LiteralPath $profilePath -Value "`n# ol local-model Claude Code lane`nif (Test-Path -LiteralPath '$laneFile') { . '$laneFile' }"
  Say "profile wired: $profilePath"; $changed = $true
} else { Say 'profile already wires the lane - skip.' }

# ---- scripts parse-check -------------------------------------------------------
foreach ($f in @('ol-shim.cjs','ol-shim-guard.cjs','ol-statusline.mjs','websearch-mcp.mjs','ol-stats.cjs','ol-appgate.cjs')) { $p = Join-Path $ToolsDir $f; if (Test-Path $p) { & node -c $p; if ($LASTEXITCODE -ne 0) { Warn "$f failed node -c" } } }

# ---- END-TO-END SMOKE TEST: prove the engine + model + config actually run -----
# runs only when something was installed this run (or -Force); a no-op re-run never pays the 20 GB load.
if (-not $NoSmokeTest -and -not $SkipModel -and ($changed -or $Force)) {
  Say 'smoke test: starting llama.cpp on the model and generating...'
  $cfg = Get-Content (Join-Path $ToolsDir 'ol-llama.json') -Raw | ConvertFrom-Json
  $blobMan = Join-Path $ModelsDir 'manifests\registry.ollama.ai\library\huihui-qwen3.6-35b-a3b\q4_k'
  $blob = $null
  if (Test-Path $blobMan) { $mj = Get-Content $blobMan -Raw | ConvertFrom-Json; $dg = ($mj.layers | Where-Object { $_.mediaType -match 'model' } | Select-Object -First 1).digest -replace ':','-'; $blob = Join-Path $ModelsDir "blobs\$dg" }
  if ($blob -and (Test-Path $blob)) {
    $port = 21655
    $a = @('--model',$blob,'--port',"$port") + @($cfg.args)
    if (Test-Path $mmproj) { $a += @('--mmproj',$mmproj) }
    $p = Start-Process -FilePath $cfg.exe -ArgumentList $a -WindowStyle Hidden -PassThru
    $ok = $false; for ($i=0;$i -lt 300;$i++){ try { if ((Invoke-RestMethod "http://127.0.0.1:$port/health" -TimeoutSec 2).status -eq 'ok'){ $ok=$true; break } } catch {}; Start-Sleep -Milliseconds 500 }
    if ($ok) {
      try {
        $r = Invoke-RestMethod "http://127.0.0.1:$port/completion" -Method Post -TimeoutSec 120 -ContentType 'application/json' -Body (@{prompt='Say hello in one word.';n_predict=16;stream=$false}|ConvertTo-Json)
        if ($r.tokens_predicted -gt 0) { Say ("SMOKE TEST PASSED - generated $($r.tokens_predicted) tokens at $([math]::Round($r.timings.predicted_per_second,1)) tok/s.") 'Green' }
        else { Warn 'smoke test: server up but no tokens generated.' }
      } catch { Warn "smoke test generation failed: $($_.Exception.Message)" }
    } else { Warn 'smoke test: llama-server did not become healthy in 150s.' }
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
  } else { Warn 'smoke test skipped: model blob not found (pull may still be running).' }
}

Say '================ DONE ================' 'Green'
if ($rewrite) { Say "Paths rewritten from F:\backup to $Root." 'Green' }
Say "Open a NEW PowerShell window and run:   ol" 'Green'
Say "Re-run this installer any time:          $INSTALL_CMD" 'Green'
