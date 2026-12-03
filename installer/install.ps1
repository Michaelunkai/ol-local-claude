<#
  install.ps1 - one-shot installer for the "ol" local-model Claude Code lane.
  Rebuilds the whole setup on a Windows 11 machine: uncensored local model (huihui-qwen3.6-35b-a3b:q4_k)
  served by llama.cpp with MTP speculative decoding, behind a never-stall shim+guard, driven by Claude Code,
  with a live tok/s status line and client-side web search.

  USAGE (from an elevated PowerShell, in the repo root):
      .\installer\install.ps1                 # default layout: F:\backup if F: exists, else C:\ai-ol
      .\installer\install.ps1 -Root 'D:\ai'   # custom install root (all paths rewritten to it)
      .\installer\install.ps1 -TavilyKey 'tvly-...'   # preload the web-search key (else prompted, optional)
      .\installer\install.ps1 -SkipModel      # skip the 20.2 GB model pull (do it later: ollama pull huihui-qwen3.6-35b-a3b:q4_k)

  REQUIREMENTS for full speed (stated honestly):
    - NVIDIA GPU, 16 GB VRAM class (tuned on RTX 5080) + recent NVIDIA driver (CUDA 13.x runtime ships in the llama.cpp zip).
      Without an NVIDIA GPU the model still runs but CPU-only and slow; the 50+ tok/s target needs the GPU.
    - ~45 GB free disk (model 20.2 GB + blobs + binaries), 32 GB+ RAM (64 GB+ recommended; pagefile on).
    - Internet for the first install (downloads Node, Ollama, Claude Code, llama.cpp, the model).
#>
[CmdletBinding()]
param(
  [string]$Root,
  [string]$TavilyKey,
  [switch]$SkipModel,
  [switch]$SkipDeps
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
function Say($m, $c = 'Cyan') { Write-Host "[ol-install] $m" -ForegroundColor $c }
function Warn($m) { Write-Host "[ol-install] $m" -ForegroundColor Yellow }
function Die($m) { Write-Host "[ol-install] ERROR: $m" -ForegroundColor Red; exit 1 }
function Have($exe) { return [bool](Get-Command $exe -ErrorAction SilentlyContinue) }

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Src = Join-Path $RepoRoot 'runtime'
if (-not (Test-Path $Src)) { Die "runtime folder not found at $Src - run this from the cloned repo." }

# ---- resolve the install layout -------------------------------------------------
if (-not $Root) { $Root = if (Test-Path 'F:\') { 'F:\backup' } else { 'C:\ai-ol' } }
$Root      = $Root.TrimEnd('\')
$ToolsDir  = Join-Path $Root 'AI\aireb-tools'
$LaneDir   = Join-Path $Root 'AI\AI-Rebuild'
$LlamaDir  = Join-Path $Root 'windowsapps\installed\llama.cpp'
$OllamaDir = Join-Path $Root 'windowsapps\installed\ollama'
$CredDir   = Join-Path $Root 'windowsapps\credentials'
$ModelsDir = Join-Path $OllamaDir 'models'
Say "install root: $Root"
foreach ($d in @($ToolsDir, $LaneDir, $LlamaDir, $OllamaDir, $CredDir, $ModelsDir, (Join-Path $ToolsDir 'ol-sessions'), (Join-Path $CredDir 'Tavily'), (Join-Path $LlamaDir 'models'))) {
  New-Item -ItemType Directory -Force -Path $d | Out-Null
}

# GPU check (full speed needs an NVIDIA GPU; driver is the one thing this script cannot install)
if (Have nvidia-smi) { Say ("GPU detected: " + ((& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader) -join '; ')) 'Green' }
else { Warn 'no NVIDIA GPU/driver detected (nvidia-smi missing). The model will run CPU-ONLY and slow. Install the NVIDIA driver for the 50+ tok/s target, then re-run.' }

# ---- 1. prerequisites: Node, Ollama, Claude Code --------------------------------
if (-not $SkipDeps) {
  if (-not (Have node)) {
    Say 'installing Node.js LTS...'
    if (Have winget) { winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements --silent } else { Warn 'winget missing - install Node.js manually from https://nodejs.org then re-run with -SkipDeps' }
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
  }
  if (-not (Have node)) { Die 'Node.js still not on PATH - open a new terminal and re-run, or install Node manually.' }

  if (-not (Have ollama)) {
    Say 'installing Ollama...'
    if (Have winget) { winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements --silent }
    else { $o = Join-Path $env:TEMP 'OllamaSetup.exe'; Invoke-WebRequest 'https://ollama.com/download/OllamaSetup.exe' -OutFile $o; Start-Process $o -ArgumentList '/VERYSILENT' -Wait }
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
  }

  if (-not (Have claude)) {
    Say 'installing Claude Code CLI...'
    npm install -g @anthropic-ai/claude-code 2>&1 | Out-Null
  }
  if (-not (Have claude)) { Warn 'claude not on PATH yet - a new terminal may be needed after install.' }
} else { Say 'skipping dependency install (-SkipDeps)' }

# ---- 2. llama.cpp CUDA build + cudart -------------------------------------------
$LlamaBuild = Join-Path $LlamaDir 'b12962'
if (-not (Test-Path (Join-Path $LlamaBuild 'llama-server.exe'))) {
  Say 'downloading llama.cpp b12962 (CUDA 13.5) + cudart...'
  $tmp = Join-Path $env:TEMP 'ollama-claude-dl'; New-Item -ItemType Directory -Force -Path $tmp | Out-Null
  $base = 'https://github.com/ggml-org/llama.cpp/releases/download/b12962'
  foreach ($asset in @('llama-b12962-bin-win-cuda-13.5-x64.zip', 'cudart-llama-bin-win-cuda-13.5-x64.zip')) {
    $zip = Join-Path $tmp $asset
    try { Invoke-WebRequest "$base/$asset" -OutFile $zip; Expand-Archive -Path $zip -DestinationPath $LlamaBuild -Force }
    catch { Warn "could not fetch $asset ($($_.Exception.Message)). Download the b12962 win-cuda build manually into $LlamaBuild and re-run." }
  }
} else { Say 'llama.cpp build already present.' }
Say "NOTE: vision needs qwen3.6-35b-a3b-mmproj-F16.gguf in $LlamaDir\models (optional; text works without it)." 'DarkGray'

# ---- 3. deploy runtime files, rewriting F:\backup -> chosen root ----------------
Say 'deploying config/runtime files...'
$rewrite = ($Root -ne 'F:\backup')
$fwdRoot = $Root -replace '\\','/'
Get-ChildItem $Src -File | ForEach-Object {
  $dest = if ($_.Name -eq 'aireb-lanes.ps1') { Join-Path $LaneDir $_.Name } else { Join-Path $ToolsDir $_.Name }
  $text = Get-Content $_.FullName -Raw
  if ($rewrite) { $text = $text -replace [regex]::Escape('F:/backup'), $fwdRoot -replace [regex]::Escape('F:\backup'), $Root }
  Set-Content -LiteralPath $dest -Value $text -NoNewline -Encoding UTF8
}

# point the engines at the real exe locations (installed paths differ from the F:\backup layout)
$ollamaExe = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if (-not $ollamaExe) { $ollamaExe = Join-Path $OllamaDir 'ollama.exe' }
[Environment]::SetEnvironmentVariable('OL_OLLAMA_EXE', $ollamaExe, 'User')
[Environment]::SetEnvironmentVariable('OLLAMA_MODELS', $ModelsDir, 'User')
$env:OLLAMA_MODELS = $ModelsDir

# ---- 4. web-search key (optional) ----------------------------------------------
$tavFile = Join-Path $CredDir 'Tavily\api.txt'
if (-not $TavilyKey -and -not (Test-Path $tavFile)) {
  $TavilyKey = Read-Host 'Tavily API key for web search (optional - press Enter to skip; search still works via headless Google/Brave/Bing)'
}
if ($TavilyKey) { Set-Content -LiteralPath $tavFile -Value $TavilyKey.Trim() -NoNewline -Encoding ASCII; Say 'web-search key saved.' }

# ---- 5. pull the model ----------------------------------------------------------
if (-not $SkipModel) {
  $already = $null; try { $already = & $ollamaExe list 2>$null | Select-String 'huihui-qwen3.6-35b-a3b' } catch {}
  if ($already) { Say 'model already pulled - skipping.' }
  else { Say 'pulling the model (huihui-qwen3.6-35b-a3b:q4_k, ~20.2 GB - this takes a while)...'; & $ollamaExe pull huihui-qwen3.6-35b-a3b:q4_k }
} else { Warn 'skipped model pull (-SkipModel). Run later:  ollama pull huihui-qwen3.6-35b-a3b:q4_k' }

# ---- 6. wire the PowerShell profile so `ol` exists ------------------------------
$laneFile = Join-Path $LaneDir 'aireb-lanes.ps1'
$profilePath = $PROFILE.CurrentUserAllHosts
New-Item -ItemType Directory -Force -Path (Split-Path $profilePath) | Out-Null
if (-not (Test-Path $profilePath)) { New-Item -ItemType File -Path $profilePath | Out-Null }
$line = ". '$laneFile'"
if (-not (Select-String -LiteralPath $profilePath -SimpleMatch $laneFile -Quiet)) {
  Add-Content -LiteralPath $profilePath -Value "`n# ol local-model Claude Code lane`nif (Test-Path -LiteralPath '$laneFile') { $line }"
  Say "added lane to profile: $profilePath"
} else { Say 'profile already wires the lane.' }

# ---- 7. quick sanity check ------------------------------------------------------
Say 'verifying scripts parse...'
foreach ($f in @('ol-shim.cjs','ol-shim-guard.cjs','ol-statusline.mjs','websearch-mcp.mjs')) {
  $p = Join-Path $ToolsDir $f; if (Test-Path $p) { & node -c $p; if ($LASTEXITCODE -ne 0) { Warn "$f failed node -c" } }
}
try { Get-Content (Join-Path $ToolsDir 'ol-llama.json') -Raw | ConvertFrom-Json | Out-Null; Say 'ol-llama.json OK' } catch { Warn 'ol-llama.json parse failed' }

Say '================ DONE ================' 'Green'
Say "Open a NEW PowerShell window and run:  ol" 'Green'
Say "First launch starts llama.cpp (loads the 20 GB model, ~15-30 s), then Claude Code on the local model." 'Green'
if ($rewrite) { Say "Paths were rewritten from F:\backup to $Root." 'Green' }
