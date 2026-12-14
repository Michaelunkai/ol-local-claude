# ool-idle-unload.ps1 - single-instance watcher (started by ool.ps1): stops the ool engine (llama-server + ol shim/guard)
# after OOL_IDLE_MIN (default 10) minutes with no ool use, so the VRAM is free again for games. Never stops a busy engine:
# needs no live ol session, no ESTABLISHED client on the guard/engine ports and an idle slot. Exits once the engine is gone.
# Restored 2026-12-14 (box21 behavior) after the F:\backup data loss.
$T = 'F:\backup\AI\aireb-tools'; $pidf = "$T\ool-idle-watch.pid"; $last = "$T\ool-last-use.txt"; $log = "$T\ool-idle-unload.log"
$min = 10; if ($env:OOL_IDLE_MIN -match '^\d+$') { $min = [int]$env:OOL_IDLE_MIN }
if (Test-Path -LiteralPath $pidf) { try { $o = [int](Get-Content -LiteralPath $pidf -Raw); if ($o -ne $PID -and (Get-Process -Id $o -ErrorAction SilentlyContinue)) { exit 0 } } catch { } }
Set-Content -LiteralPath $pidf -Value $PID
function Test-Busy {
    foreach ($f in @(Get-ChildItem -LiteralPath "$T\ol-sessions" -File -ErrorAction SilentlyContinue)) { if (Get-Process -Id ([int]$f.Name) -ErrorAction SilentlyContinue) { return $true } }
    $est = @(netstat -ano -p TCP | Select-String 'ESTABLISHED' | Where-Object { $_ -match '127\.0\.0\.1:(21449|21465|21467)\s' })
    if ($est.Count) { return $true }
    try { $sl = Invoke-RestMethod -Uri 'http://127.0.0.1:21449/slots' -TimeoutSec 3; if (@($sl | Where-Object { $_.is_processing }).Count) { return $true } } catch { }
    return $false
}
try {
    while ($true) {
        Start-Sleep -Seconds 60
        if (-not (Get-Process llama-server -ErrorAction SilentlyContinue)) { break }
        $age = 0; try { $age = ((Get-Date) - [datetime](Get-Content -LiteralPath $last -Raw).Trim()).TotalMinutes } catch { $age = 999 }
        if ($age -lt $min -or (Test-Busy)) { continue }
        "$(Get-Date -f s) idle $([int]$age) min - stopping engine" | Add-Content $log
        Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'ol-shim' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        break
    }
} finally { Remove-Item -LiteralPath $pidf -ErrorAction SilentlyContinue }
