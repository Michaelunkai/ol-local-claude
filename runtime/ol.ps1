# ol wrapper: lets cmd.exe / Windows PowerShell 5.1 / any shell run the ol lane (function lives in aireb-lanes.ps1)
. 'F:\backup\AI\AI-Rebuild\aireb-lanes.ps1'
$ec = ol @args
if ($ec -is [int]) { exit $ec }
