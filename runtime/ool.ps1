# ool wrapper: lets cmd.exe / Windows PowerShell 5.1 / any shell run the ol lane (function lives in aireb-lanes.ps1)
# ralp s2 fix: never capture ol's output into a variable (it swallowed the whole answer in cmd / powershell.exe) - stream it live;
# the function's own int return value is taken as the exit code, not printed.
# ralp box6: interactive ool window goes ONLY to the second monitor (not the main one), one-time move, no polling
# ralp s2 (user: time from the millisecond it starts to the millisecond it finishes)
$env:OOL_T0 = (Get-Date).ToString('o'); $oolSw = [Diagnostics.Stopwatch]::StartNew()
if ($env:OOL_QUIET -ne '1') { Write-Host (' ool ' + (Get-Date -Format 'HH:mm:ss') + '  0.0s  start') -ForegroundColor DarkGray }
if (-not ($args -contains '-p') -and -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected) {
  try {
    $oldLib = $env:LIB; $env:LIB = ''
    Add-Type -Namespace OolWin -Name U -MemberDefinition '[DllImport("kernel32.dll")] public static extern System.IntPtr GetConsoleWindow(); [DllImport("user32.dll")] public static extern bool MoveWindow(System.IntPtr h, int x, int y, int w, int h2, bool r);' -ErrorAction Stop
    $env:LIB = $oldLib
    Add-Type -AssemblyName System.Windows.Forms
    $sec = [System.Windows.Forms.Screen]::AllScreens | Where-Object { -not $_.Primary } | Select-Object -First 1
    if ($sec) { $h = [OolWin.U]::GetConsoleWindow(); if ($h -ne [IntPtr]::Zero) { [void][OolWin.U]::MoveWindow($h, $sec.WorkingArea.X, $sec.WorkingArea.Y, 1100, 720, $true) } }
  } catch { }
}
# ralp box21: stamp last use; a watcher unloads the engine after 10 min idle (frees VRAM for games), one watcher at a time
try {
  $T = 'F:\backup\AI\aireb-tools'; Set-Content -LiteralPath "$T\ool-last-use.txt" -Value (Get-Date -Format o)
  $wp = "$T\ool-idle-watch.pid"; $alive = $false
  if (Test-Path -LiteralPath $wp) { $wpid = [int](Get-Content -LiteralPath $wp -Raw); $alive = [bool](Get-Process -Id $wpid -ErrorAction SilentlyContinue) }
  if (-not $alive) { Start-Process -WindowStyle Hidden -FilePath powershell.exe -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File',"$T\ool-idle-unload.ps1" }
} catch { }
# 2026-12-14 SELF-HEAL: F:\backup lost the whole kit once (lanes, tools, engine, model). Any missing piece -> ool-repair.ps1
# (copy kept here on C: so it survives an F: loss) restores it from the GitHub repo + downloads; still broken -> one red line, exit 1.
$oolKit = @('F:\backup\AI\AI-Rebuild\aireb-lanes.ps1', 'F:\backup\AI\aireb-tools\ool4-llama-t1.json', 'F:\backup\AI\aireb-tools\ol-shim-guard.cjs', 'F:\backup\AI\aireb-tools\ol-mcp.json', 'F:\backup\AI\llama-b13036-cuda13.5\llama-server.exe')
if (@($oolKit | Where-Object { -not (Test-Path -LiteralPath $_) }).Count) {
  $rp = if (Test-Path -LiteralPath 'F:\backup\AI\aireb-tools\ool-repair.ps1') { 'F:\backup\AI\aireb-tools\ool-repair.ps1' } else { Join-Path $PSScriptRoot 'ool-repair.ps1' }
  if (Test-Path -LiteralPath $rp) { & powershell -NoProfile -ExecutionPolicy Bypass -File $rp }
  if (@($oolKit | Where-Object { -not (Test-Path -LiteralPath $_) }).Count) { Write-Host 'ool: kit still incomplete after self-repair - see the ool-repair lines above' -ForegroundColor Red; exit 1 }
}
. 'F:\backup\AI\AI-Rebuild\aireb-lanes.ps1'
$ec = $null
ool @args | ForEach-Object { if ($_ -is [int]) { $ec = $_ } else { $_ } }
$code = if ($ec -is [int]) { $ec } elseif ($LASTEXITCODE -is [int]) { $LASTEXITCODE } else { 0 }; if ($env:OOL_QUIET -ne '1') { Write-Host (' ool ' + (Get-Date -Format 'HH:mm:ss') + '  ' + ('{0:N1}' -f $oolSw.Elapsed.TotalSeconds) + 's  finish: ' + $(if ($code -eq 0) { 'ok' } else { 'failed' }) + ' (exit ' + $code + ') - total ' + $oolSw.ElapsedMilliseconds + ' ms') -ForegroundColor DarkGray }
if ($ec -is [int]) { exit $ec }
if ($LASTEXITCODE -is [int]) { exit $LASTEXITCODE }

