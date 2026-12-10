# push-verified.ps1 - copy verified live files into runtime/, byte-compare, gate, commit and push.
# Usage: powershell -File tools/push-verified.ps1 -Files ol-shim.cjs,ol-stats.cjs -Message "ol: ..."
param(
    [Parameter(Mandatory = $true)][string[]]$Files,
    [Parameter(Mandatory = $true)][string]$Message,
    [string]$LiveRoot = 'F:/backup/AI/aireb-tools',
    [string]$RepoRoot = 'F:/backup/AI/ol-local-claude-repo'
)
$ErrorActionPreference = 'Stop'
$runtime = Join-Path $RepoRoot 'runtime'
$secretPattern = 'sk-|ghp_|api[_-]?key|token|password|Bearer'

# 1. Pre-flight: every live file must exist and be non-empty
foreach ($n in $Files) {
    $live = Join-Path $LiveRoot $n
    if (-not (Test-Path -LiteralPath $live)) { throw "live file missing: $live" }
    if ((Get-Item -LiteralPath $live).Length -eq 0) { throw "live file empty: $live" }
}

# 2. Copy live -> repo runtime/ and byte-compare
foreach ($n in $Files) {
    $live = Join-Path $LiveRoot $n
    $dst = Join-Path $runtime $n
    Copy-Item -LiteralPath $live -Destination $dst -Force
    $a = [System.IO.File]::ReadAllBytes($live)
    $b = [System.IO.File]::ReadAllBytes($dst)
    if ($a.Length -ne $b.Length) { throw "size mismatch: $n" }
    for ($i = 0; $i -lt $a.Length; $i++) { if ($a[$i] -ne $b[$i]) { throw "byte mismatch at $i in $n" } }
    Write-Output "match: $n ($($a.Length) bytes)"
}

# 3. Parse gates: node --check for .cjs/.mjs/.js, PowerShell parse for .ps1
foreach ($n in $Files) {
    $dst = Join-Path $runtime $n
    if ($n -match '\.(cjs|mjs|js)$') {
        & node --check $dst
        if ($LASTEXITCODE -ne 0) { throw "node --check failed: $n" }
    } elseif ($n -match '\.ps1$') {
        $code = Get-Content -LiteralPath $dst -Raw
        $null = [scriptblock]::Create($code)
    }
    # secret scan on each file being pushed
    if (Select-String -LiteralPath $dst -Pattern $secretPattern -Quiet) { throw "secret-pattern hit, aborting: $n" }
    Write-Output "gate ok: $n"
}

# 4. Commit and push with trailers
Set-Location -LiteralPath $RepoRoot
$paths = $Files | ForEach-Object { "runtime/$_" }
& git add -- $paths
if ($LASTEXITCODE -ne 0) { throw 'git add failed' }
$body = @"
$Message

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01RZRLoRoDn5c64fYQbzcTBj
"@
& git commit -m $body
if ($LASTEXITCODE -ne 0) { throw 'git commit failed (nothing staged or hook rejected)' }
& git push origin master
if ($LASTEXITCODE -ne 0) { throw 'git push failed' }
Write-Output "pushed: $(& git rev-parse --short HEAD)"
