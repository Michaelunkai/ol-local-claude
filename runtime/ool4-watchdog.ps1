# ool4 in-run speed watchdog (restored 2026-12-14 from the a12 build: same behavior as the live one, cheaper sampler).
# Sampler: [System.Diagnostics.Process]::GetProcesses() + TotalProcessorTime deltas (no Get-Counter).
# Idle: 15 s tick when ol-tps.json says no request is live; 4 s while live.
# DWM VRAM read skipped entirely while $SAFE (old code read the GPU counter every 14 s and then always continued).
param([int]$ParentPid, [int]$Port = 21449, [int]$MaxDwmMB = 1200)
$T = 'F:\backup\AI\aireb-tools'; $log = "$T\ool4-watchdog.log"; $stop = "$T\ool4-watchdog.stop"
Remove-Item -LiteralPath $stop -ErrorAction SilentlyContinue
$keep = @('llama-server', 'system', 'idle', 'registry', 'memcompression', 'smss', 'csrss', 'wininit', 'winlogon', 'lsass', 'services', 'dwm', 'audiodg', 'secure system')
$deny = @('vmmem', 'claude', 'ralp-daemon', 'explorer', 'msedgewebview2', 'conhost', 'terminal', 'windowsterminal', 'taskmgr', 'nvidia', 'nvcontainer', 'svchost', 'ctfmon', 'sihost', 'fontdrvhost', 'searchhost', 'shellexperiencehost', 'startmenuexperiencehost', 'runtimebroker', 'cmd', 'bash', 'sh', 'git', 'ssh')
# ralp 2317 box5: engine stays NORMAL, dwm never restarted. $SAFE also blocks High priority. Sustained CPU hogs (2 samples > 40%) -> BelowNormal, restored at exit.
$SAFE = $true
$demoted = @{}; $hot = @{}; $prevCpu = @{}; $prevT = $null; $script:live = $false
$spf = "$T\ol-tps.json"; $splog = "$T\ool4-speed.log"; $spsum = "$T\ool4-speed.json"; $lastSeq = -1; $bursts = New-Object System.Collections.ArrayList

function Get-DwmMB {
    $d = Get-Process dwm -ErrorAction SilentlyContinue | Select-Object -First 1; if (-not $d) { return 0 }
    $g = (Get-Counter '\GPU Process Memory(*)\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples
    return [int](($g | Where-Object { $_.InstanceName -match "pid_$($d.Id)_" } | Measure-Object CookedValue -Sum).Sum / 1MB)
}

function Step-Hogs {
    # CPU% over the real elapsed wall time, same scale as Get-Counter '% Processor Time' (100 = one full core).
    $tn = [DateTime]::UtcNow
    $dt = if ($script:prevT) { ($tn - $script:prevT).TotalSeconds } else { 0 }
    $script:prevT = $tn
    Get-Process llama-server -ErrorAction SilentlyContinue | ForEach-Object { try { if ($_.PriorityClass -ne 'Normal') { $_.PriorityClass = 'Normal' } } catch { } }
    $cur = @{}; $seen = @{}
    foreach ($p in [System.Diagnostics.Process]::GetProcesses()) {
        try {
            $id = $p.Id; if ($id -le 4 -or $id -eq $PID -or $id -eq $ParentPid) { continue }
            $cpu = $p.TotalProcessorTime.TotalSeconds; $cur[$id] = $cpu
            if ($dt -le 0 -or -not $prevCpu.ContainsKey($id)) { continue }
            $pct = ($cpu - $prevCpu[$id]) / $dt * 100
            if ($pct -le 40) { continue }
            $n = $p.ProcessName.ToLower()
            if ($keep -contains $n -or $deny -contains $n -or $n -eq '_total' -or $demoted.ContainsKey($id)) { continue }
            $seen[$id] = 1
            if (-not $hot.ContainsKey($id)) { $hot[$id] = 1; continue }   # first hot sample = remember only; demote on the 2nd consecutive one
            $cmd = ''; try { $cmd = (Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction Stop).CommandLine } catch { }
            if ($cmd -match 'ol-shim|ool4-watchdog|llama-server|ol-reaper') { continue }
            $old = [string]$p.PriorityClass
            if ($old -in 'Normal', 'AboveNormal', 'High') { $p.PriorityClass = 'BelowNormal'; $demoted[$id] = $old; "$(Get-Date -f s) demoted $n pid $id ($([int]$pct)% cpu) $old -> BelowNormal" | Add-Content $log }
        } catch { }
    }
    $script:prevCpu = $cur
    foreach ($k in @($hot.Keys)) { if (-not $seen.ContainsKey($k)) { $hot.Remove($k) } }
}

# speed log: one line per finished generation burst (>= 64 tokens) from ol-tps.json; also sets $script:live for the tick interval
function Step-Speed {
    try { $j = Get-Content -LiteralPath $spf -Raw -ErrorAction Stop | ConvertFrom-Json } catch { $script:live = $true; return }
    $script:live = [bool]$j.live
    if ($j.live -or [int]$j.last_tokens -lt 64 -or [double]$j.last_tps -le 0) { return }
    $key = "$($j.last_tps)/$($j.last_tokens)"; if ($key -eq $script:lastSeq) { return }; $script:lastSeq = $key
    [void]$bursts.Add([double]$j.last_tps); if ($bursts.Count -gt 50) { $bursts.RemoveAt(0) }
    $low = @($bursts | Where-Object { $_ -lt 65 }).Count
    "$(Get-Date -f s) tps=$($j.last_tps) tok=$($j.last_tokens) ttft_ms=$($j.ttft_ms) below65=$low/$($bursts.Count)" | Add-Content $splog
    try { @{ time = (Get-Date).ToString('o'); last = [double]$j.last_tps; min = ($bursts | Measure-Object -Minimum).Minimum; avg = [math]::Round(($bursts | Measure-Object -Average).Average, 1); below65 = $low; n = $bursts.Count } | ConvertTo-Json | Set-Content -LiteralPath $spsum } catch { }
}

"$(Get-Date -f s) watchdog start parent=$ParentPid max=$MaxDwmMB " | Add-Content $log
$last = [datetime]::MinValue
while ((Get-Process -Id $ParentPid -ErrorAction SilentlyContinue) -and -not (Test-Path -LiteralPath $stop)) {
    Start-Sleep -Seconds $(if ($script:live) { 4 } else { 15 })
    Step-Speed
    Step-Hogs
    if ($SAFE) { continue }   # no DWM read, no restart, no port 21449 call while SAFE
    $now = Get-Date
    if (($now - $last).TotalSeconds -lt 60) { continue }
    $mb = Get-DwmMB
    if ($mb -le $MaxDwmMB) { continue }
    $busy = $true; try { $sl = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/slots" -TimeoutSec 3; $busy = [bool](@($sl | Where-Object { $_.is_processing }).Count) } catch { $busy = $true }
    if ($busy) { continue }
    $last = Get-Date
    "$(Get-Date -f s) dwm $mb MB > $MaxDwmMB - reclaiming" | Add-Content $log
    try { $p = Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -PassThru -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "$T\ool4-dwm-reclaim.ps1"; [void]$p.WaitForExit(10000) } catch { "$(Get-Date -f s) ERR $($_.Exception.Message)" | Add-Content $log }
}
foreach ($id in @($demoted.Keys)) { try { (Get-Process -Id $id -ErrorAction Stop).PriorityClass = $demoted[$id]; "$(Get-Date -f s) restored pid $id -> $($demoted[$id])" | Add-Content $log } catch { } }
Remove-Item -LiteralPath $stop -ErrorAction SilentlyContinue
"$(Get-Date -f s) watchdog end" | Add-Content $log
