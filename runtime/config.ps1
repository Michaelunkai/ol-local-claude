# config.ps1 - shared helpers for the AI-Rebuild kit 
 
$script:AIRebDir = if ($PSLzRoot_LanesConfig) { $PSLzRoot_LanesConfig } else { $PSScriptRoot } 
$script:AIRebLogFile = Join-Path $script:AIRebDir 'aireb.log' 
$script:AIRebServerState = Join-Path $script:AIRebDir '.server-state' 
 
# default local model for every launcher in this kit
# (speed law v5 2026-10-28, user order 'no less than 60 t/s at all times': Q4_K_M is 21 GB
# on the 16 GB card and spill-crawls at 0.3-5 t/s, freezing real sessions - measured. The
# Q2_K variant is the SAME model family at 142-214 t/s measured on this machine. Explicit
# --force-raw still runs Q4_K_M, and the lanes' VRAM budget auto-switches it back if ever
# requested directly.)
# 2026-10-29 SINGLE-MODEL fleet: Qwen3.8-27B HauhauCS (uncensored, vision, MTP). The tach
# connects /v1 calls to the tuned llama-server :8090 when up; ollama serves it otherwise.
$AIREB_DEFAULT_MODEL = 'qwen38-27b-hauhau:latest'
 
function Write-AirebLog { 
    param([string]$Message) 
    $line = ('[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message) 
    Write-Host $line 
    try { Add-Content -Path $script:AIRebLogFile -Value $line -Encoding utf8 } catch { } 
}
 
function Get-AirebOllamaHost { 
    $h = $env:OLLAMA_HOST 
    if (-not $h) { $h = [Environment]::GetEnvironmentVariable('OLLAMA_HOST', 'User') } 
    if (-not $h) { $h = [Environment]::GetEnvironmentVariable('OLLAMA_HOST', 'Machine') } 
    if (-not $h) { $h = '127.0.0.1:11434' } 
    return $h 
} 
 
function Get-AirebBaseUrl { return ('http://' + (Get-AirebOllamaHost)) } 
 
function Get-AirebBlobDir { 
    $m = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'Machine') 
    if (-not $m) { $m = $env:OLLAMA_MODELS } 
    if (-not $m) { $m = 'F:\backup\ollama\models' } 
    return (Join-Path $m 'blobs') 
} 
 
function Get-AirebModelList { 
    $ml = Join-Path $script:AIRebDir 'models.txt' 
    $out = @() 
    if (Test-Path $ml) { 
        foreach ($l in (Get-Content $ml)) { 
            $t = $l.Trim() 
            if ($t -and (-not $t.StartsWith('#'))) { $out += $t } 
        } 
    } 
    return $out 
}
 
function Test-AirebAdmin { 
    $id = [Security.Principal.WindowsIdentity]::GetCurrent() 
    $p = New-Object Security.Principal.WindowsPrincipal($id) 
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator) 
} 
 
function Test-AirebServerUp { 
    try { 
        $r = Invoke-RestMethod -Uri ((Get-AirebBaseUrl) + '/api/version') -TimeoutSec 5 
        return ($null -ne $r.version) 
    } catch { return $false } 
} 
 
function Get-AirebFastFingerprint { 
    $parts = @( 
        'OLLAMA_FLASH_ATTENTION=' + [Environment]::GetEnvironmentVariable('OLLAMA_FLASH_ATTENTION', 'Machine'), 
        'OLLAMA_KV_CACHE_TYPE=' + [Environment]::GetEnvironmentVariable('OLLAMA_KV_CACHE_TYPE', 'Machine'), 
        'OLLAMA_NUM_PARALLEL=' + [Environment]::GetEnvironmentVariable('OLLAMA_NUM_PARALLEL', 'Machine'), 
        'OLLAMA_MAX_LOADED_MODELS=' + [Environment]::GetEnvironmentVariable('OLLAMA_MAX_LOADED_MODELS', 'Machine'), 
        'HOST=' + (Get-AirebOllamaHost) 
    ) 
    $s = $parts -join ';' 
    $sha = [Security.Cryptography.SHA256]::Create() 
    $bytes = $sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($s)) 
    return (([BitConverter]::ToString($bytes)) -replace '-', '') 
}

