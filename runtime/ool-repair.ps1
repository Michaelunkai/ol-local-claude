# ool-repair.ps1 - self-heal for the ool (Qwen4-35B-A3B on llama.cpp) lane. Brings back ANY missing piece and leaves
# existing files alone (-Force re-copies the repo runtime). Called automatically by ool.ps1 / ool4 when the kit is broken.
# Pieces: lane files (AI-Rebuild), runtime (aireb-tools), tier ladder, llama.cpp b13036 CUDA build, the Ollama model blob.
# Source of truth = https://github.com/Michaelunkai/ol-local-claude (runtime/). A copy of this script lives in
# C:\Users\Admin\.local\bin so it survives an F: loss. Exit 0 = kit complete, 1 = something could not be restored.
param([switch]$Force, [switch]$Quiet, [switch]$CheckOnly)
$ErrorActionPreference = 'Continue'; $ProgressPreference = 'SilentlyContinue'
$T = 'F:\backup\AI\aireb-tools'; $L = 'F:\backup\AI\AI-Rebuild'; $Repo = 'F:\backup\AI\ol-local-claude-repo'
$RepoUrl = 'https://github.com/Michaelunkai/ol-local-claude.git'
$LlamaDir = 'F:\backup\AI\llama-b13036-cuda13.5'; $LlamaTag = 'b13036'
$Model = 'hf.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF:Q4_K_M'
$Store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if (-not $Store) { $Store = 'F:\backup\windowsapps\installed\ollama\models' }
$OllamaExe = 'F:\backup\windowsapps\installed\ollama\ollama.exe'
function Say($m, $c = 'DarkGray') { if (-not $Quiet -or $c -eq 'Red') { Write-Host "ool-repair: $m" -ForegroundColor $c } }
$need = [ordered]@{
    "$L\aireb-lanes.ps1" = 'runtime\aireb-lanes.ps1'; "$L\config.ps1" = 'runtime\config.ps1'
    "$T\ol-shim.cjs" = 'runtime\ol-shim.cjs'; "$T\ol-shim-guard.cjs" = 'runtime\ol-shim-guard.cjs'; "$T\ol-appgate.cjs" = 'runtime\ol-appgate.cjs'
    "$T\ol-statusline.mjs" = 'runtime\ol-statusline.mjs'; "$T\websearch-mcp.mjs" = 'runtime\websearch-mcp.mjs'; "$T\aireb-search.cjs" = 'runtime\aireb-search.cjs'
    "$T\aireb-search-daemon.cjs" = 'runtime\aireb-search-daemon.cjs'; "$T\ol-mcp.json" = 'runtime\ol-mcp.json'; "$T\ol-local-settings.json" = 'runtime\ol-local-settings.json'; "$T\ol-local-settings-oneshot.json" = 'runtime\ol-local-settings-oneshot.json'
    "$T\ol-settings.json" = 'runtime\ol-settings.json'; "$T\ol-reaper.ps1" = 'runtime\ol-reaper.ps1'; "$L\ol-reaper.ps1" = 'runtime\ol-reaper.ps1'
    "$T\ol-llama.json" = 'runtime\ol-llama.json'; "$T\ol2-llama.json" = 'runtime\ol2-llama.json'; "$T\gpt-oss-harmony.jinja" = 'runtime\gpt-oss-harmony.jinja'
    "$T\ol-stats.cjs" = 'runtime\ol-stats.cjs'; "$T\ol-stats.cmd" = 'runtime\ol-stats.cmd'; "$T\claude-trust-seed.cjs" = 'runtime\claude-trust-seed.cjs'
    "$T\ool4-llama-fast65k.json" = 'runtime\ool4-llama-fast65k.json'; "$T\ool4-gen-tiers.ps1" = 'runtime\ool4-gen-tiers.ps1'; "$T\ool4-watchdog.ps1" = 'runtime\ool4-watchdog.ps1'
    "$T\ool4-dwm-reclaim.ps1" = 'runtime\ool4-dwm-reclaim.ps1'; "$T\ool-idle-unload.ps1" = 'runtime\ool-idle-unload.ps1'; "$T\ool-repair.ps1" = 'runtime\ool-repair.ps1'
}
function Get-Missing {
    $m = @($need.Keys | Where-Object { -not (Test-Path -LiteralPath $_) })
    foreach ($n in 1..3) { if (-not (Test-Path -LiteralPath "$T\ool4-llama-t$n.json")) { $m += "$T\ool4-llama-t$n.json" } }
    if (-not (Test-Path -LiteralPath "$LlamaDir\llama-server.exe") -or -not (Test-Path -LiteralPath "$LlamaDir\ggml-cuda.dll")) { $m += "$LlamaDir\llama-server.exe" }
    if (-not (Get-OolModelBlob)) { $m += "model $Model" }
    return , $m
}
function Get-OolModelBlob {
    $parts = $Model -split ':', 2
    foreach ($mfDir in 'manifests', 'manifests-v2') {
        $mf = Join-Path $Store ($mfDir + '\' + ($parts[0] -replace '/', '\') + '\' + $parts[1])
        if (-not (Test-Path -LiteralPath $mf)) { continue }
        try {
            $layer = @((Get-Content -LiteralPath $mf -Raw | ConvertFrom-Json).layers | Where-Object { $_.mediaType -eq 'application/vnd.ollama.image.model' })[0]
            $b = Join-Path $Store ('blobs\' + (([string]$layer.digest) -replace ':', '-'))
            if ((Test-Path -LiteralPath $b) -and (Get-Item -LiteralPath $b).Length -eq [int64]$layer.size) { return $b }
        } catch { }
    }
    return $null
}
$missing = Get-Missing
if ($missing.Count -eq 0 -and -not $Force) { Say 'kit complete' ; exit 0 }
if ($CheckOnly) { $missing | ForEach-Object { Say "missing: $_" 'Yellow' }; exit 1 }
Say ("restoring " + $missing.Count + " missing piece(s): " + (($missing | ForEach-Object { Split-Path $_ -Leaf }) -join ', ')) 'Yellow'
New-Item -ItemType Directory -Force -Path $T, $L, "$T\ol-sessions" | Out-Null

# 1) repo checkout (clone, or fast-forward an existing one)
$git = (Get-Command git -ErrorAction SilentlyContinue).Source; if (-not $git -and (Test-Path 'C:\Program Files\Git\cmd\git.exe')) { $git = 'C:\Program Files\Git\cmd\git.exe' }
if ($git) {
    if (Test-Path -LiteralPath "$Repo\.git") { & $git -C $Repo pull -q --ff-only 2>&1 | Out-Null }
    else { & $git clone -q $RepoUrl $Repo 2>&1 | Out-Null }
}
if (-not (Test-Path -LiteralPath "$Repo\runtime")) {   # no git: zip of master
    try { $z = Join-Path $env:TEMP 'ol-local-claude.zip'; Invoke-WebRequest 'https://github.com/Michaelunkai/ol-local-claude/archive/refs/heads/master.zip' -OutFile $z -UseBasicParsing; $x = Join-Path $env:TEMP 'ol-local-claude-x'; Remove-Item $x -Recurse -Force -ErrorAction SilentlyContinue; Expand-Archive $z $x -Force; New-Item -ItemType Directory -Force $Repo | Out-Null; Copy-Item "$x\ol-local-claude-master\*" $Repo -Recurse -Force } catch { Say "repo download failed: $($_.Exception.Message)" 'Red' }
}
# 2) runtime files: copy only what is missing (or all with -Force)
foreach ($k in $need.Keys) {
    $src = Join-Path $Repo $need[$k]
    if ((-not (Test-Path -LiteralPath $k) -or $Force) -and (Test-Path -LiteralPath $src)) { Copy-Item -LiteralPath $src -Destination $k -Force; Say "restored $k" }
}
if (-not (Test-Path -LiteralPath "$T\appforge\appforge.py") -and (Test-Path -LiteralPath "$Repo\runtime\appforge")) { robocopy "$Repo\runtime\appforge" "$T\appforge" /E /NFL /NDL /NJH /NJS /NP | Out-Null; Say 'restored appforge' }
$bin = Join-Path $env:USERPROFILE '.local\bin'
foreach ($w in 'ool.ps1', 'ool.cmd', 'ol.ps1', 'ol.cmd') { if (-not (Test-Path -LiteralPath "$bin\$w") -and (Test-Path -LiteralPath "$Repo\runtime\$w")) { Copy-Item "$Repo\runtime\$w" "$bin\$w"; Say "restored $bin\$w" } }
if (Test-Path -LiteralPath "$T\ool-repair.ps1") { try { Copy-Item -LiteralPath "$T\ool-repair.ps1" -Destination "$bin\ool-repair.ps1" -Force } catch { } }
# 3) tier ladder
if (@(1..3 | Where-Object { -not (Test-Path -LiteralPath "$T\ool4-llama-t$_.json") }).Count -and (Test-Path -LiteralPath "$T\ool4-gen-tiers.ps1")) { & powershell -NoProfile -ExecutionPolicy Bypass -File "$T\ool4-gen-tiers.ps1" | Out-Null; Say 'tier ladder regenerated' }
# 4) llama.cpp CUDA build
if (-not (Test-Path -LiteralPath "$LlamaDir\llama-server.exe") -or -not (Test-Path -LiteralPath "$LlamaDir\ggml-cuda.dll")) {
    Say "downloading llama.cpp $LlamaTag CUDA 13.5 build..." 'Yellow'
    $dl = Join-Path $env:TEMP 'ool-llama-dl'; New-Item -ItemType Directory -Force $dl, $LlamaDir | Out-Null
    foreach ($a in "llama-$LlamaTag-bin-win-cuda-13.5-x64.zip", 'cudart-llama-bin-win-cuda-13.5-x64.zip') {
        $z = Join-Path $dl $a
        try { Invoke-WebRequest "https://github.com/ggml-org/llama.cpp/releases/download/$LlamaTag/$a" -OutFile $z -UseBasicParsing; Expand-Archive $z $LlamaDir -Force } catch { Say "download $a failed: $($_.Exception.Message)" 'Red' }
    }
}
# 5) the model blob (Ollama store; llama.cpp reads the blob directly)
if (-not (Get-OolModelBlob)) {
    Say "pulling $Model into $Store (~36 GB, resumable)..." 'Yellow'
    $hostUrl = [Environment]::GetEnvironmentVariable('OLLAMA_HOST', 'User'); if (-not $hostUrl) { $hostUrl = 'http://127.0.0.1:21434' }
    $env:OLLAMA_HOST = $hostUrl; $env:OLLAMA_MODELS = $Store
    $up = $false; try { $null = Invoke-RestMethod "$hostUrl/api/version" -TimeoutSec 3; $up = $true } catch { }
    if (-not $up -and (Test-Path -LiteralPath $OllamaExe)) { Start-Process -WindowStyle Hidden -FilePath $OllamaExe -ArgumentList 'serve'; for ($i = 0; $i -lt 40 -and -not $up; $i++) { Start-Sleep -Milliseconds 500; try { $null = Invoke-RestMethod "$hostUrl/api/version" -TimeoutSec 2; $up = $true } catch { } } }
    if ($up) { & $OllamaExe pull $Model } else { Say 'Ollama server not reachable - cannot pull the model' 'Red' }
}
$left = Get-Missing
if ($left.Count) { $left | ForEach-Object { Say "STILL MISSING: $_" 'Red' }; exit 1 }
Say 'kit complete - ool ready' 'Green'; exit 0
