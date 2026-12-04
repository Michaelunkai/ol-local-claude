# ol-reaper: zero-resource default (user demand 2026-12-02). Started hidden by `ol`, one instance.
# Every 20 s: when NO ol session is alive (registry), nobody is connected to Ollama :21434 or the
# ol-shim :21435 for 2 checks in a row, and no model was loaded by someone else with a normal
# (short) keep_alive -> unload models, stop ollama + llama-server + ol-shim, exit.
# Exits by itself once the stack is gone. Log: F:\backup\AI\aireb-tools\ol-reaper.log
param([int]$Port = 21434, [int]$EverySec = 20)
$ErrorActionPreference = 'SilentlyContinue'
$mx = New-Object Threading.Mutex($false, 'Global\ol-reaper')
if (-not $mx.WaitOne(0)) { exit 0 }
$reg = 'F:\backup\AI\aireb-tools\ol-sessions'; $log = 'F:\backup\AI\aireb-tools\ol-reaper.log'
function W($s) { Add-Content -LiteralPath $log -Value ((Get-Date -f 'yyyy-MM-dd HH:mm:ss') + ' ' + $s) }
W "start pid=$PID"
$idle = 0
while ($true) {
    Start-Sleep -Seconds $EverySec
    $stack = @(Get-Process ollama, llama-server)
    $shim = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object { $_.CommandLine -match 'ol-shim' })
    if (-not $stack.Count -and -not $shim.Count) { W 'stack gone - exit'; break }
    $live = @(Get-ChildItem -LiteralPath $reg -File | Where-Object { Get-Process -Id ([int]$_.Name) })
    $mine = @($stack | ForEach-Object { $_.Id }) + @($shim | ForEach-Object { [int]$_.ProcessId }) + @(0, $PID)
    $cl = @(Get-NetTCPConnection -RemotePort $Port, 21435 -State Established | Where-Object { $mine -notcontains [int]$_.OwningProcess })
    $foreign = $false
    try { foreach ($m in @((Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/ps" -TimeoutSec 5).models)) { if (([datetime]$m.expires_at - (Get-Date)).TotalDays -lt 1) { $foreign = $true } } } catch { }
    $warm = $false; try { $wu = [datetime]::Parse((Get-Content -LiteralPath 'F:\backup\AI\aireb-tools\ol-warm-until.txt' -Raw).Trim(), $null, 'RoundtripKind'); $warm = (Get-Date) -lt $wu } catch { }   # SPEED warm window (OL_WARM_MIN)
    if ($live.Count -or $cl.Count -or $foreign -or $warm) { $idle = 0; continue }
    $idle++
    if ($idle -lt 2) { continue }
    try { foreach ($m in @((Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/ps" -TimeoutSec 5).models)) { $null = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$Port/api/generate" -ContentType 'application/json' -Body (@{ model = $m.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 30 } } catch { }
    $shim | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
    Get-Process ollama, llama-server | Stop-Process -Force
    W 'idle: no ol session, no client -> stopped ollama, llama-server, ol-shim'
    break
}
$mx.ReleaseMutex()
