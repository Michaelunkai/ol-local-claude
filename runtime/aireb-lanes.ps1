# ============================================================================
# aireb-lanes.ps1 - AI-Rebuild lane functions (restored 2026-10-28)
# ALL lane functions are SIMPLE functions on purpose: no param() attributes,
# so -p and every claude flag passes through untouched.
# ============================================================================

$script:AIREB_ROOT = if ($PSLzRoot_Lanes) { $PSLzRoot_Lanes } else { $PSScriptRoot }
if (-not $script:AIREB_ROOT) { $script:AIREB_ROOT = 'F:\backup\ai\AI-Rebuild' }

function Resolve-AirebClaude {
    # PATH first, then known install dirs (claude.exe lives in ~\.local\bin, often missing from PATH); fixes PATH for this session.
    $c = Get-Command claude -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return $c }
    foreach ($p in @((Join-Path $env:USERPROFILE '.local\bin\claude.exe'), (Join-Path $env:APPDATA 'npm\claude.cmd'), (Join-Path $env:LOCALAPPDATA 'Programs\claude\claude.exe'))) {
        if (Test-Path -LiteralPath $p) {
            $d = Split-Path -Parent $p
            if (($env:Path -split ';') -notcontains $d) { $env:Path = $d + ';' + $env:Path }
            return [pscustomobject]@{ Source = $p }
        }
    }
}

$airebCfg = Join-Path $script:AIREB_ROOT 'config.ps1'
if (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'config.ps1')) { . (Join-Path $PSScriptRoot 'config.ps1') } elseif (Get-Command PSLzFileBlock -ErrorAction SilentlyContinue) { . (PSLzFileBlock 'LanesConfig') }   # ralp box3: the F: file is the single source; profile PSLZ copies removed
if (Get-Variable -Name AIREB_DEFAULT_MODEL -ErrorAction SilentlyContinue) {
    $script:AIREB_DEFAULT_MODEL = $AIREB_DEFAULT_MODEL
} else {
    $script:AIREB_DEFAULT_MODEL = 'hf.co/mradermacher/Qwen3.6-35B-A3B-abliterated-GGUF:Q4_K_M'
    $AIREB_DEFAULT_MODEL = $script:AIREB_DEFAULT_MODEL
}

$script:AIREB_BRIDGE_URL = 'http://127.0.0.1:4000'
$script:AIREB_NIM_URL    = 'http://127.0.0.1:5015'   # 2026-12-08 ralp D10: NIM shim moved to gwb (nvidia\anthropic-shim.mjs :5015 -> key-rotating proxy :5460); old :4015 retired
$script:AIREB_OLLAMA_URL = 'http://127.0.0.1:11435'

function Test-AirebPortUp {
    $c = $null
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $r = $c.BeginConnect('127.0.0.1', $args[0], $null, $null)
        $ok = $r.AsyncWaitHandle.WaitOne(1200, $false)
        if ($ok -and $c.Connected) { return $true }
        return $false
    } catch { return $false }
    finally { if ($c) { $c.Close() } }
}

function Get-AirebKey {
    foreach ($p in @((Join-Path $script:AIREB_ROOT '.litellm-th-master-key.txt'), "$env:USERPROFILE\.litellm-th-master-key.txt")) {
        if (Test-Path -LiteralPath $p) { return (Get-Content -LiteralPath $p -Raw).Trim() }
    }
    return ''
}

function Write-AirebLaneLog {
    try {
        [void][IO.Directory]::CreateDirectory($script:AIREB_ROOT)   # log dir may be missing -> create, never a silent $Error entry
        [IO.File]::AppendAllText((Join-Path $script:AIREB_ROOT 'aireb.log'), ('[' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '] ' + ($args -join ' ') + [Environment]::NewLine), [Text.Encoding]::UTF8)
    } catch { }
}

function Save-AirebEnv {
    $script:airebSavedEnv = @{}
    foreach ($n in @('CLAUDE_CODE_SDK_HAS_HOST_AUTH_REFRESH','CLAUDE_CODE_OAUTH_TOKEN','ANTHROPIC_BASE_URL','ANTHROPIC_MODEL','ANTHROPIC_CUSTOM_MODEL_OPTION','ANTHROPIC_API_KEY','ANTHROPIC_AUTH_TOKEN','ANTHROPIC_DEFAULT_SONNET_MODEL','ANTHROPIC_DEFAULT_OPUS_MODEL','ANTHROPIC_DEFAULT_HAIKU_MODEL','ANTHROPIC_SMALL_FAST_MODEL','AIReb_ALLOW_STOP','CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC','ENABLE_TOOL_SEARCH','API_TIMEOUT_MS','CLAUDE_CODE_MAX_RETRIES','CLAUDE_CODE_MAX_OUTPUT_TOKENS','CLAUDE_CODE_MAX_CONTEXT_TOKENS')) {
        $script:airebSavedEnv[$n] = [Environment]::GetEnvironmentVariable($n, 'Process')
    }
}

function Restore-AirebEnv {
    if (-not (Get-Variable -Name airebSavedEnv -Scope Script -ErrorAction SilentlyContinue)) { return }
    foreach ($k in @($script:airebSavedEnv.Keys)) {
        $v = $script:airebSavedEnv[$k]
        [Environment]::SetEnvironmentVariable($k, $v, 'Process')   # .NET: unset var never lands in $Error
    }
}

function Ensure-LiteLLMProxy {
    if (Test-AirebPortUp 4000) { return $true }
    $spawn = Join-Path $script:AIREB_ROOT 'litellm-spawn.ps1'
    if (-not (Test-Path -LiteralPath $spawn)) { Write-Host 'AI-Rebuild: litellm-spawn.ps1 missing - bridge cannot start' -ForegroundColor Red; return $false }
    Write-Host 'AI-Rebuild: starting litellm bridge on 127.0.0.1:4000 (readiness up to 150s)...' -ForegroundColor Yellow
    Start-Process -WindowStyle Hidden -FilePath 'powershell' -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File', $spawn)
    $deadline = (Get-Date).AddSeconds(150)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 1500
        if (Test-AirebPortUp 4000) { Write-Host 'AI-Rebuild: bridge is up on 127.0.0.1:4000' -ForegroundColor Green; return $true }
    }
    Write-Host 'AI-Rebuild: bridge did NOT come up within 150s' -ForegroundColor Red
    return $false
}

function Set-AirebTrust {
    # mark the current folder trusted in ~/.claude.json so the workspace trust dialog
    # never appears; silently no-ops on any error (never block a lane launch)
    try {
        $seed = 'F:\backup\AI\aireb-tools\claude-trust-seed.cjs'
        if (Test-Path -LiteralPath $seed) {
            $null = & node $seed (Get-Location).Path 2>$null
        }
    } catch { }
}

function Ensure-NimShim {
    # ralp D10 (2026-12-08): NIM lanes (ol5/ol6/oln) need the gwb NIM shim (:5015) + rotating key proxy (:5460); start both hidden if down.
    $nv = 'F:\backup\AI\gwb\nvidia'
    if (-not (Test-AirebPortUp 5460) -and (Test-Path -LiteralPath "$nv\nvidia-proxy.cjs")) { try { Start-Process -WindowStyle Hidden -FilePath 'node' -ArgumentList "$nv\nvidia-proxy.cjs" -WorkingDirectory $nv } catch { } }
    if (-not (Test-AirebPortUp 5015) -and (Test-Path -LiteralPath "$nv\anthropic-shim.mjs")) { try { Start-Process -WindowStyle Hidden -FilePath 'node' -ArgumentList "$nv\anthropic-shim.mjs" -WorkingDirectory $nv } catch { } }
    $deadline = (Get-Date).AddSeconds(20)
    while ((Get-Date) -lt $deadline) { if ((Test-AirebPortUp 5015) -and (Test-AirebPortUp 5460)) { return $true }; Start-Sleep -Milliseconds 300 }
    Write-Host 'AI-Rebuild: NIM shim :5015 did NOT come up' -ForegroundColor Red
    return $false
}

function Ensure-Tach {
    # live t/s telemetry proxy on 127.0.0.1:4016; lanes fall back to direct URLs if it
    # cannot start, so it can never break a lane
    if (Test-AirebPortUp 4016) { return $true }
    $tach = 'F:\backup\AI\aireb-tools\aireb-tach.cjs'
    if (-not (Test-Path -LiteralPath $tach)) { return $false }
    try { Start-Process -WindowStyle Hidden -FilePath 'node' -ArgumentList $tach } catch { return $false }
    $deadline = (Get-Date).AddSeconds(6)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Milliseconds 250
        if (Test-AirebPortUp 4016) { return $true }
    }
    return $false
}

# VRAM law (kit doctrine, v2 2026-10-28): a model bigger than VRAM crawls on CPU spill and
# freezes sessions - but a lane must NEVER hard-block the user. Oversized requests are
# auto-switched to the largest installed variant of the SAME model that fits; --force-raw
# runs the requested model as-is for those who insist.
# VRAM law (kit doctrine, v3 2026-10-28, user order): the DEFAULT is Q4_K_M (21.2 GB on a
# 16 GB card - partial CPU offload accepted by explicit user order). The budget is raised
# to 24 GiB so Q4_K_M passes; anything even bigger still auto-switches to the largest
# fitting variant of the same model (--force-raw overrides as always).
# SPEED law (kit doctrine, v4 2026-10-28 06:20, user order 'make it always work as fast
# as possible'): dense-27B models (huihui-coder390 family) pin num_ctx 81920 MAX - measured:
# 81920 = 13 GB 100% GPU; 102400 = 14 GB 7% CPU spill (slower prefill+decode). MoE models
# (Q2_K/Q4_K_M) may keep 102400 - their KV fits. Do NOT re-bump coder390 past 81920.
# Image-bearing requests always route to the vision model (tach VISION law, coder390 has
# the only mmproj). Claude Code contextWindow map for all ollama models = 64000 (compaction
# fires with jump budget; the 86k-context goal-session death cannot recur).
$script:AIREB_VRAM_BUDGET_BYTES = 15032385536  # 14 GiB
# SPEED law (kit doctrine, v5 2026-10-28, user order 'no less than 60 t/s at all times,
# at least 10x faster'): v3's 24 GiB budget is REVOKED - it let the 21 GB Q4_K_M run at
# CPU-spill crawl (0.3-5 t/s measured, real sessions stalled 4+ minutes). 14 GiB is the
# real 16 GB-card law: anything bigger auto-switches to the largest same-model variant
# that fits (Q4_K_M -> Q2_K, same family, 142-214 t/s measured). --force-raw overrides.

function Test-AirebModelFitsVram {
    # $args[0] = model name. $true = allowed (fits, unknown, or ollama unreachable - fail open).
    try { $tags = Invoke-RestMethod -Uri ($script:AIREB_OLLAMA_URL + '/api/tags') -TimeoutSec 5 } catch { return $true }
    foreach ($m in @($tags.models)) {
        if ($m.name -eq $args[0] -or $m.model -eq $args[0]) {
            if ([int64]$m.size -gt $script:AIREB_VRAM_BUDGET_BYTES) { return $false }
            return $true
        }
    }
    return $true
}

function Resolve-AirebFittingModel {
    # $args[0] = requested local model. NEVER blocks: an oversized request is auto-switched
    # to the largest installed variant of the same model that fits VRAM, else the kit
    # default. Fitting/unknown/unreachable requests pass through unchanged (fail open).
    $requested = [string]$args[0]
    try { $tags = Invoke-RestMethod -Uri ($script:AIREB_OLLAMA_URL + '/api/tags') -TimeoutSec 5 } catch { return $requested }
    $exact = $null
    $variants = @()
    $base = $requested.Split(':')[0]
    foreach ($m in @($tags.models)) {
        if ($m.name -eq $requested -or $m.model -eq $requested) { $exact = $m }
        if ($m.name -eq $base -or $m.name -like ($base + ':*')) { $variants += $m }
    }
    if (-not $exact) { return $requested }
    if ([int64]$exact.size -le $script:AIREB_VRAM_BUDGET_BYTES) { return $requested }
    $reqGb = [math]::Round([int64]$exact.size / 1GB, 1)
    $fitting = @($variants | Where-Object { [int64]$_.size -le $script:AIREB_VRAM_BUDGET_BYTES } | Sort-Object -Property size -Descending)
    if ($fitting.Count -gt 0) {
        $swap = [string]$fitting[0].name
        $swapGb = [math]::Round([int64]$fitting[0].size / 1GB, 1)
        Write-Host ('AI-Rebuild AUTO-SWITCH: ' + $requested + ' (' + $reqGb + ' GB) exceeds the 14 GiB VRAM budget and would freeze on CPU spill - running ' + $swap + ' (' + $swapGb + ' GB), the largest same-model variant that fits. Add --force-raw to run the big one anyway.') -ForegroundColor Yellow
        return $swap
    }
    Write-Host ('AI-Rebuild AUTO-SWITCH: ' + $requested + ' (' + $reqGb + ' GB) exceeds the 14 GiB VRAM budget and no installed variant of that model fits - running the kit default instead. Add --force-raw to run the big one anyway.') -ForegroundColor Yellow
    return $script:AIREB_DEFAULT_MODEL
}

function Test-AirebTemplateVerified {
    # $args[0] = model name. True = the model's GGUF blob was verified landmine-free at its
    # CURRENT mtime. A re-pull of identical content keeps its digest (content hash) but
    # always rewrites the file - only the mtime comparison proves the patch is still in it.
    $model = [string]$args[0]
    try {
        $t = Invoke-RestMethod -Uri ($script:AIREB_OLLAMA_URL + '/api/tags') -TimeoutSec 5
        $entry = @($t.models | Where-Object { $_.name -eq $model -or $_.model -eq $model }) | Select-Object -First 1
        if (-not $entry) { return $true }
        $mp = 'F:\backup\ollama\models\blobs\sha256-' + $entry.digest
        if (-not (Test-Path -LiteralPath $mp)) { $mp = 'F:\backup\ollama\models\manifests\' + ($model -replace ':', '/') }
        if (-not (Test-Path -LiteralPath $mp)) { return $true }
        $manifest = Get-Content -LiteralPath $mp -Raw | ConvertFrom-Json
        $modelLayer = @($manifest.layers | Where-Object { $_.mediaType -eq 'application/vnd.ollama.image.model' }) | Select-Object -First 1
        if (-not $modelLayer) { return $true }
        $bsha = ([string]$modelLayer.digest) -replace ':', '-'
        $bp = 'F:\backup\ollama\models\blobs\' + $bsha
        $cs = 'F:\backup\AI\aireb-tools\.template-clean.json'
        if (-not (Test-Path -LiteralPath $bp) -or -not (Test-Path -LiteralPath $cs)) { return $false }
        $clean = Get-Content -LiteralPath $cs -Raw | ConvertFrom-Json
        $rec = $clean.PSObject.Properties[$bsha]
        return ($null -ne $rec -and [int64]$rec.Value.m -eq ([IO.File]::GetLastWriteTimeUtc($bp)).Ticks)
    } catch { return $true }
}

# --plugin-dir args that give the local lane the same plugins/skills as a normal (desktop-app, account-synced) session.
# Everything is discovered at launch, so new synced plugins/skills appear without edits. Works on PS 5.1 and 7.
function Get-AirebParityPluginArgs {
    $dirs = New-Object System.Collections.Generic.List[string]
    $home2 = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.claude'   # 2026-12-14: not $env:USERPROFILE - some terminals redirect it (seen: ...\ollama\config)
    # 1) account-synced plugins (ralp, ruflo-ai-team, desktop-commander, agentic-council, ...)
    $ps = Join-Path $home2 'plugins\synced'
    if (Test-Path -LiteralPath $ps) {
        Get-ChildItem -LiteralPath $ps -Directory -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1 | ForEach-Object {
            Get-ChildItem -LiteralPath $_.FullName -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName '.claude-plugin\plugin.json') } | ForEach-Object { $dirs.Add($_.FullName) }
        }
    }
    # 2) inline plugin dirs (settings.json env CLAUDE_CODE_PLUGIN_DIRS; the desktop app sets the same list)
    $pd = $env:CLAUDE_CODE_PLUGIN_DIRS
    if (-not $pd) { try { $pd = (Get-Content -LiteralPath (Join-Path $home2 'settings.json') -Raw -ErrorAction Stop | ConvertFrom-Json).env.CLAUDE_CODE_PLUGIN_DIRS } catch { } }
    if ($pd) { foreach ($d in ($pd -split ';')) { if ($d -and (Test-Path -LiteralPath $d)) { $dirs.Add($d) } } }
    # 3) account-synced Anthropic skills -> wrapper plugin 'anthropic-skills' (junction re-pointed to the newest sync dir)
    $ss = Join-Path $home2 'skills\synced'
    $src = $null
    if (Test-Path -LiteralPath $ss) { $src = Get-ChildItem -LiteralPath $ss -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch '^\.' } | Sort-Object LastWriteTime -Descending | Select-Object -First 1 }
    if ($src) {
        $wp = 'F:\backup\AI\aireb-tools\ol-parity\anthropic-skills'
        try {
            if (-not (Test-Path -LiteralPath (Join-Path $wp '.claude-plugin'))) { New-Item -ItemType Directory -Force -Path (Join-Path $wp '.claude-plugin') | Out-Null }
            $pj = Join-Path $wp '.claude-plugin\plugin.json'
            if (-not (Test-Path -LiteralPath $pj)) { [IO.File]::WriteAllText($pj, '{"name":"anthropic-skills","version":"1.0.0","description":"ol lane parity: the account-synced Anthropic skills of this machine"}') }
            $j = Join-Path $wp 'skills'
            $cur = $null; if (Test-Path -LiteralPath $j) { $cur = (Get-Item -LiteralPath $j -Force).Target }
            if ("$cur" -ne $src.FullName) { if (Test-Path -LiteralPath $j) { cmd /c rmdir "$j" | Out-Null }; New-Item -ItemType Junction -Path $j -Target $src.FullName | Out-Null }
            $dirs.Add($wp)
        } catch { }
    }
    $out = @(); foreach ($d in ($dirs | Select-Object -Unique)) { $out += @('--plugin-dir', $d) }
    return $out
}

function Invoke-AirebClaudeLane {
    # args[0]=base url  args[1]=model  args[2]=key|nokey  rest = claude args
    $baseUrl = $args[0]; $model = $args[1]; $useKey = $args[2]
    $rest = @()
    if ($args.Count -gt 3) { $rest = $args[3..($args.Count-1)] }
    if ($baseUrl -eq $script:AIREB_OLLAMA_URL) {
        $clean = @($rest | Where-Object { "$_" -ne '--force-raw' -and "$_" -ne '--raw' })
        if ($clean.Count -ne $rest.Count) { $rest = $clean }
        else { $model = Resolve-AirebFittingModel $model }
        # zero-window guarantee: verify the blob BEFORE claude's first request can hit a
        # fresh landmine (pull-and-instantly-use, watchdog dead, anything). Waits for any
        # in-flight patch, then proceeds - by construction the session starts clean.
        if (-not (Test-AirebTemplateVerified $model)) {
            Write-Host 'AI-Rebuild: model blob changed - verifying templates before launch...' -ForegroundColor Yellow
            & powershell -NoProfile -ExecutionPolicy Bypass -File 'F:\backup\AI\aireb-tools\watchdog-patch.ps1' -Wait | Out-Null
        }
    }
    Save-AirebEnv
    try {
        Set-AirebTrust
        $env:ANTHROPIC_BASE_URL = $baseUrl
        # ol direct mode: tach is hardwired to :11435 and treats any other Ollama port as
        # cloud (speed-floor kills + bridge rescue) -> requests hang. Talk to Ollama directly.
        if (-not $script:AIREB_DIRECT -and (Ensure-Tach)) {
            try { $env:ANTHROPIC_BASE_URL = 'http://127.0.0.1:4016/t/' + ([Uri]$baseUrl).Port } catch { }
        }
        $env:ANTHROPIC_MODEL = $model
        $env:ANTHROPIC_CUSTOM_MODEL_OPTION = $model   # s9: registers the id so claude.exe emits no [claude-code:unrecognized_model] notice (real source fix, all lanes)
        $env:ANTHROPIC_DEFAULT_SONNET_MODEL = $model
        $env:ANTHROPIC_DEFAULT_OPUS_MODEL = $model
        # Small/fast slot (background JSON tasks: goal verifier, titles, haiku calls) must
        # NEVER ride the 2-bit local quant (invalid JSON) and must NEVER ride an upstream
        # reasoning model (opencode-best's bridge upstream burns its whole small budget on
        # hidden thinking and returns EMPTY text - the goal verifier then fails JSON
        # validation forever; verified live 2026-10-28: 3/4 calls empty via the bridge).
        # NIM lightning is safe now because the shim ALWAYS suppresses thinking:
        # fence-free parseable JSON at max_tokens=100 in 0.3-0.6s - verified live 4/4 via
        # /t/4015 and 2/2 via /t/11435 with a dummy token (tach swaps in the master key on
        # the nvidia/* reroute, so this authenticates from EVERY lane, incl. nokey ollama).
        $env:CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC = '1'
        $env:ENABLE_TOOL_SEARCH = 'false'   # local model: deferred tools come back as tool_reference blocks only Anthropic expands -> ToolSearch loop; send every tool schema up front
        $env:ANTHROPIC_SMALL_FAST_MODEL = 'nvidia/nemotron-3.5-lightning-30b-a3b'
        $env:ANTHROPIC_DEFAULT_HAIKU_MODEL = 'nvidia/nemotron-3.5-lightning-30b-a3b'
        # s14 NOTICE-FIX (gateway lanes): through tach, send claude-sonnet-5-5-gw-<id> (claude.exe knows the family -> no [claude-code:unrecognized_model]); tach strips the prefix back to the real upstream id. OL_KEEP_MODEL_ID=1 reverts.
        if (-not $script:AIREB_DIRECT -and "$env:ANTHROPIC_BASE_URL" -match ':4016/t/' -and $env:OL_KEEP_MODEL_ID -ne '1') {
            foreach ($gv in 'ANTHROPIC_MODEL','ANTHROPIC_CUSTOM_MODEL_OPTION','ANTHROPIC_DEFAULT_SONNET_MODEL','ANTHROPIC_DEFAULT_OPUS_MODEL','ANTHROPIC_SMALL_FAST_MODEL','ANTHROPIC_DEFAULT_HAIKU_MODEL') { $gx = [Environment]::GetEnvironmentVariable($gv, 'Process'); if ($gx -and $gx -notmatch '^claude-') { [Environment]::SetEnvironmentVariable($gv, 'claude-sonnet-5-5-gw-' + $gx, 'Process') } }
        }
        if ($script:AIREB_DIRECT) {
            # s7: llama-server ignores the request model field; claude.exe prints [claude-code:unrecognized_model] for any non-Anthropic id, so send a known id (real fix, not a stderr filter)
            if ($env:OL_KEEP_MODEL_ID -eq '0') { $model = 'claude-sonnet-5-5'; $env:ANTHROPIC_MODEL = $model; $env:ANTHROPIC_DEFAULT_SONNET_MODEL = $model; $env:ANTHROPIC_DEFAULT_OPUS_MODEL = $model } else { $env:OL_KEEP_MODEL_ID = '1'; $env:ANTHROPIC_MODEL = $model; $env:ANTHROPIC_DEFAULT_SONNET_MODEL = $model; $env:ANTHROPIC_DEFAULT_OPUS_MODEL = $model }   # 2026-12-09: keep the real Qwen4 id by default so the window shows the local model (set OL_KEEP_MODEL_ID=0 to revert)
            # no tach reroute in direct mode: the nvidia/* small slot would 404 on Ollama
            $env:ANTHROPIC_SMALL_FAST_MODEL = $model
            $env:ANTHROPIC_DEFAULT_HAIKU_MODEL = $model
            $env:API_TIMEOUT_MS = '3600000'          # long local prefills never time out
            $env:ENABLE_TOOL_SEARCH = 'true'         # ralp s3 box 6/10: the process-env 'false' above beat ol-local-settings.json -> ALL 343 tool schemas (491 KB, ~107k tokens) went in every request: 'Prompt is too long' on the 32k engine, 10 s+ prefill. ol-shim expands tool_reference blocks locally, so deferral is safe here.
            $env:CLAUDE_CODE_MAX_RETRIES = '30'      # ride out transient faults without looping forever on real errors
            $env:CLAUDE_CODE_MAX_OUTPUT_TOKENS = '16384'   # 2026-12-03: autocompact buffer = max output + ~13k; 32000 made ol compact at 50% of the window
            $env:CLAUDE_CODE_MAX_CONTEXT_TOKENS = '131072'   # matches llama.cpp -c 131072 (ol-llama.json). 64K was tried for speed but Claude Code floors CLAUDE_CODE_AUTO_COMPACT_WINDOW at 100k, so a 64K server would overflow -> error. 128K + --prio 1 still does ~93 tok/s under load.
            # ralp box 13 (user 05:09 screenshot: 'cargo' not recognized, exe not at target\release): the Rust toolchain lives in F:\backup\rust (CARGO_HOME) and
            # was never on PATH; CARGO_BUILD_TARGET (Machine scope) moved every exe to target\<triple>\release. Fix both for this lane's process.
            # WindowsApps = winget (t15rust2: 'winget' not recognized); each entry is prepended, so the last one (F:\backup\rust\cargo\bin) ends up first
            foreach ($rb in "$env:LOCALAPPDATA\Microsoft\WindowsApps", "$env:USERPROFILE\.cargo\bin", 'F:\backup\rust\cargo\bin') { if ((Test-Path $rb) -and ($env:Path -notmatch [regex]::Escape($rb))) { $env:Path = "$rb;$env:Path" } }
            # 2026-12-04: real python.exe (+Scripts: pip, pytest) first on PATH: models wasted turns on 'python not found' / the .cmd shim (T3/T8/T9 olreal2)
            foreach ($py in @(Get-ChildItem -Path (Join-Path $env:APPDATA 'uv\python\cpython-3.13*-windows-x86_64-none') -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1)) { foreach ($pd in @((Join-Path $py.FullName 'Scripts'), $py.FullName)) { if (Test-Path -LiteralPath $pd) { $env:Path = (@($pd) + @(($env:Path -split ';') | Where-Object { $_ -and $_.TrimEnd('\') -ne $pd.TrimEnd('\') })) -join ';' } } }   # ralp s2: MOVE to the front (it was already on PATH behind WindowsApps -> 'python' hit the Store alias, exit 49, in s2-55/T9)
            foreach ($tb in 'F:\backup\windowsapps\installed\winlibs\mingw64\bin', "$env:LOCALAPPDATA\Microsoft\WinGet\Links") { if ((Test-Path -LiteralPath $tb) -and ($env:Path -notmatch [regex]::Escape($tb))) { $env:Path = "$tb;$env:Path" } }   # gcc + ffmpeg (Toolchain boxes 49/58)
            Remove-Item Env:CARGO_BUILD_TARGET, Env:CARGO_TARGET_DIR -ErrorAction SilentlyContinue
# ralp box 22 (t15rust3): the model ran 'rustup default stable-x86_64-pc-windows-msvc'; there are no VS Build Tools, so msvc picks Git's link.exe and every
# build fails. RUSTUP_TOOLCHAIN beats 'rustup default', so pin gnu for this lane's process (and its children) whatever the model does.
$env:RUSTUP_HOME = 'F:\backup\rust\rustup'; $env:CARGO_HOME = 'F:\backup\rust\cargo'; $env:RUSTUP_TOOLCHAIN = 'stable-x86_64-pc-windows-gnu'
            $env:PYTHONUTF8 = '1'; $env:PYTHONIOENCODING = 'utf-8'   # ralp box 1 (user: 'as playable as possible ... coding encoding, language'): Python/tools print any language (Hebrew, emoji) without UnicodeEncodeError on cp1252 consoles
        }
        # ralp s2 (2026-12-08): gateway model ids (deepseek, nvidia/*, opencode-best) are unknown to Claude Code -> every run printed 'doesn't recognize the model ... assumes 1m tokens' and would never compact before a 128k provider limit. Pin the real window.
        if (-not $env:CLAUDE_CODE_MAX_CONTEXT_TOKENS) { $env:CLAUDE_CODE_MAX_CONTEXT_TOKENS = '131072' }
        # ralp D10 (2026-12-08): a lane never uses host-managed OAuth (Claude desktop sets CLAUDE_CODE_SDK_HAS_HOST_AUTH_REFRESH=1 -> claude sent its sk-ant token, shim answered 401 invalid key, -p printed nothing)
        [Environment]::SetEnvironmentVariable('CLAUDE_CODE_SDK_HAS_HOST_AUTH_REFRESH', $null, 'Process'); [Environment]::SetEnvironmentVariable('CLAUDE_CODE_OAUTH_TOKEN', $null, 'Process')
        if ($useKey -eq 'key') {
            $k = Get-AirebKey
            $env:ANTHROPIC_AUTH_TOKEN = $k
        } else {
            $env:ANTHROPIC_AUTH_TOKEN = 'oll-lane'
        }
        $isOneShot = $false
        foreach ($a in $rest) { if ("$a" -eq '-p' -or "$a" -eq '--print') { $isOneShot = $true } }
        if ($isOneShot) { $env:AIReb_ALLOW_STOP = '1' }
        $claudeCmd = Resolve-AirebClaude
        if (-not $claudeCmd) { Write-Host 'AI-Rebuild: claude.exe not found on PATH' -ForegroundColor Red; return }
        # user settings.json forces ENABLE_TOOL_SEARCH=true (env in settings beats process env); a local model only gets tool_reference blocks back -> ToolSearch loop. --settings outranks user settings, ol lane only.
        # 2026-12-03: the direct local lane (ol) gets ol-local-settings.json instead: tool search ON (ol-shim expands tool_reference locally), 128k window, 16k output reserve.
        $olSet = if ($script:AIREB_DIRECT -and (Test-Path 'F:/backup/AI/aireb-tools/ol-local-settings.json')) { 'F:/backup/AI/aireb-tools/ol-local-settings.json' } else { 'F:/backup/AI/aireb-tools/ol-settings.json' }
        # s14 SPEED: one-shot (-p) runs skip every user/plugin hook (SessionStart/UserPromptSubmit/Stop hooks add seconds to a trivial answer); OL_ONESHOT_HOOKS=1 keeps them
        if ($isOneShot -and $script:AIREB_DIRECT -and $env:OL_ONESHOT_HOOKS -ne '1' -and (Test-Path 'F:/backup/AI/aireb-tools/ol-local-settings-oneshot.json')) { $olSet = 'F:/backup/AI/aireb-tools/ol-local-settings-oneshot.json' }
        if (Test-Path $olSet) { $rest = @('--settings', $olSet) + @($rest) }
        # local quant drowns in 100s of MCP/skill/agent tools (steer3d: Skill called 10x instead of Bash -> max_turns). Core built-ins only; OL_ALL_TOOLS=1 keeps the full set.
        # 2026-12-03: auto mode's safety classifier runs on Anthropic's server and never gets through a local lane -> "Auto mode can't check actions" dialog stops the turn. Lanes never use auto mode: bypassPermissions unless the caller passed a mode.
        if (-not ($rest | Where-Object { "$_" -eq '--permission-mode' -or "$_" -eq '--dangerously-skip-permissions' })) { $rest = @('--permission-mode', 'bypassPermissions') + @($rest) }
        # 2026-12-03: cwd = $HOME makes ~/.claude/settings.json (the app's USER file) load as PROJECT settings -> its deny list (TaskList/TaskGet/TaskCreate/TaskUpdate/TodoWrite/WebFetch) warns "matches no tool" and kills lane tools. Drop 'project' there.
        $srcs = 'project,local'; try { if ((Resolve-Path -LiteralPath (Get-Location).Path).Path.TrimEnd('\') -ieq $HOME.TrimEnd('\')) { $srcs = 'local' } } catch { }
        # 2026-12-03: built-in WebSearch is an Anthropic server tool (always errors on a local model) and built-in WebFetch is bot-blocked (Reddit 403). Lane gets the client-side websearch MCP instead (web_search = Google/Tavily; web_fetch = real headless Edge, passes Reddit/Cloudflare).
        # 2026-12-03 FULL PARITY (ol direct lane): same user settings, MCP servers, skills, slash commands, plugins and agents as a normal Claude session;
        # hooks are OFF in this lane (ol-local-settings.json disableAllHooks:true): the global PreToolUse Bash hooks (rtk/caveman-blocks/token-savior/memory) intermittently spawn-fail under the local model's heavy concurrent tool use -> "PreToolUse:Bash hook failed" noise, and they each add 10 s+ before first token (LEAN-CLI law). The lane does not need them; the shim already rewrites/guards Bash.
        # MCP tools stay deferred behind ToolSearch (ol-shim expands them) so the window is not eaten by schemas. The lane's search server is named 'olweb'
        # because the user deny list blocks mcp__websearch (desktop-app rule). OL_LEAN=1 = the old core-tools-only lane.
        if ($script:AIREB_DIRECT -and $env:OL_LEAN -ne '1') {
            $full = 'user,project,local'; if ($srcs -eq 'local') { $full = 'user,local' }   # in $HOME the user file would load twice
            if (-not ($rest -contains '--setting-sources')) { $rest = @('--mcp-config', 'F:/backup/AI/aireb-tools/ol-mcp.json', '--setting-sources', $full) + @($rest) }
            # s2 SPEED (measured 3.4 s -> 1.2 s warm one-shot): the user/plugin MCP servers (figma, vercel, crosswalk ...) are spawned at start of every -p run = 2+ s; one-shot keeps ONLY the lane's own olweb search/fetch server (ol-mcp.json) + all built-in tools. OL_MCP_ALL=1 (or an explicit --mcp-config / --strict-mcp-config from the caller) restores every MCP server.
            if ($isOneShot -and $env:OL_MCP_ALL -ne '1' -and -not ($rest -contains '--strict-mcp-config')) { $rest = @('--strict-mcp-config') + @($rest) }
            # s2 round 9 SPEED: one-shot -p never schedules wakeups/workflows/code-review reports; their 4 tool schemas (~14k chars, ~3.5k tokens) cost ~0.9 s of cold prefill. OL_TOOLS_FULL=1 keeps them.
            if ($isOneShot -and $env:OL_TOOLS_FULL -ne '1' -and -not ($rest -contains '--disallowedTools') -and -not ($rest -contains '--disallowed-tools')) { $rest = @('--disallowedTools', 'Workflow,ScheduleWakeup,ReportFindings,ListAgents') + @($rest) }
            # 2026-12-04 PARITY+ : the plugins and skills a normal session gets from the desktop app / claude.ai account sync
            # (ralp, ruflo-ai-team, desktop-commander, agentic-council, the 62 anthropic-skills) and the CLAUDE_CODE_PLUGIN_DIRS
            # inline plugins are loaded with --plugin-dir, and the PowerShell tool is on - same tools as a normal Claude session.
            $env:CLAUDE_CODE_USE_POWERSHELL_TOOL = '1'
            # s3 SPEED (measured warm one-shot 5.4-6.4 s -> 1.2-2.3 s): plugin/skill parity costs ~4 s of start; a plain -p question needs none of it. Kept ON for interactive, for any -p whose prompt starts with a slash command (skills), or OL_PARITY=1.
            $oneShotSlash = $false; foreach ($a in $rest) { if ("$a".TrimStart().StartsWith('/')) { $oneShotSlash = $true } }
            if (-not ($rest -contains '--plugin-dir') -and (-not $isOneShot -or $oneShotSlash -or $env:OL_PARITY -eq '1')) { $rest = @(Get-AirebParityPluginArgs) + @($rest) }
        }
        elseif ($env:OL_ALL_TOOLS -ne '1' -and -not ($rest -contains '--tools')) { $rest = @('--tools', 'Bash,Read,Write,Edit,Glob,Grep,TodoWrite', '--strict-mcp-config', '--mcp-config', 'F:/backup/AI/aireb-tools/ol-mcp.json', '--disable-slash-commands', '--setting-sources', $srcs) + @($rest) }
        # 2026-12-03: the model wrote Python against an invented API (api.btdig.com/api/v0/search -> HTTP Error 404). Steer every online lookup to the two web tools.
        if (-not ($rest -contains '--append-system-prompt')) { $rest = @('--append-system-prompt', ('WEB FACTS: never add a year to a search query unless the user names one (your sense of the current year is old - the date in your context is the truth); a version, price or date you report must be copied exactly as written in fetched page text (full x.y.z version, e.g. the Download Python x.y.z button), never rounded or guessed from a table header; if the fetched text was cut before the answer, fetch again with a larger max_chars. ONLINE ACCESS: for anything on the internet use mcp__olweb__web_search (find pages) and mcp__olweb__web_fetch (read a page; it runs a real browser, waits out Cloudflare-style checks, and falls back to archived copies); load them with ToolSearch if they are not in your tool list yet. Never write curl/Python/PowerShell HTTP scripts against guessed API endpoints or URLs - take URLs from web_search results. NEVER invent a github.com / api.github.com/repos / raw.githubusercontent.com path from a project name you half-remember: a wrong owner/repo returns HTTP 404 Not Found. First web_search the project, open the real repo URL from the results, and only then hit its API or releases. A 404/Not Found means the path is wrong - search again for the correct one, never retry the same guess. WORKING DIRECTORY: you run inside the current working directory - run pwd if unsure. Create and edit files with paths INSIDE it (a relative name like ./name or a path under the current folder). NEVER write to a drive root such as F:\ or C:\ - Windows denies it (EPERM: operation not permitted). Everything you build belongs in the folder you are currently in unless told otherwise. POWERSHELL via the Bash tool: the Bash tool is Git Bash, which EXPANDS $ inside double quotes, so powershell -Command "... 2>$null ... $_ ..." reaches PowerShell as broken text (error: Missing file specification after redirection operator). For any PowerShell: either wrap the -Command text in SINGLE quotes, or (preferred for more than a trivial line) write a .ps1 file in the current folder and run it with powershell -NoProfile -ExecutionPolicy Bypass -File ./name.ps1. SPEED: answer in the fewest, fastest steps - for a simple question one quick tool call and a short answer. NEVER reply with a question back (no "Full recursive list?", no "What would you like me to list?"): act on the most useful reading and give the result - for a drive that is its top-level folders and files. A request to list or show what is in X means the top level of X (one level, -Depth 1 at most), never a recursive walk of a whole drive (millions of files, minutes). Recurse only into a specific sub-folder or when the user asks for every file; always narrow with -Filter / -Include / Select-Object -First. Prefer one PowerShell call over many; never re-run a command that already answered. RIGOR: do the entire task, not just the easy part; before you report something done, prove it with one real command; be decisive and never stop early or ask for permission - you already have full permission to read, write, run commands and finish the work. BUILD AND VERIFY: put code into files with the Write tool - never paste code or a fake run as your answer. After writing, really run it: python -m py_compile <file>, the tests (python -m pytest -q, or python -m unittest), then launch the program; report only the real output of those commands, never invented output; if a check fails, fix the file and run it again until it passes. SPEC CHECK: the user request is the spec - every explicit detail in it (exact exception type such as ValueError, function and file names, output format, values) must hold exactly; write at least one test per explicit detail that asserts the user wording, not what your code happens to do (division by zero told to raise ValueError means a test with assertRaises(ValueError)); before you say done, re-read the request line by line and check each item against the real files and outputs. LIBRARIES: never use ToolSearch, multiagents guides or web search to look up a code library or crate - write the code with the API you know, put the dependency in Cargo.toml / requirements and let cargo / pip resolve it; fix compile errors from the real compiler output. MISSING TOOLS: if a compiler or command is not recognized (cargo, rustc, node, go, gcc, pip ...), install it yourself at once (Rust is in F:\backup\rust\cargo\bin and is pinned to the GNU toolchain stable-x86_64-pc-windows-gnu, which links by itself: never run rustup default / toolchain install for msvc, never add a .cargo/config.toml linker or --target; if a link fails, read the real error and fix the code or Cargo.toml; else winget install -e --silent --accept-package-agreements --accept-source-agreements <id>, python -m pip install, npm i) and continue - NEVER end with build, install or run steps for the user; the task is done only when the requested result (for example the .exe) exists on disk and runs, and you name its real path (Rust: target\release\<name>.exe; confirm with Test-Path). SPEC CHECK: before you say DONE, re-read the request of the user word for word and list every explicit detail it names (exact exception types such as ValueError, function/file/class names, argument order, output formats, messages, numbers); write tests that assert exactly those details (e.g. pytest.raises(ValueError) when the request says ValueError - never accept ZeroDivisionError or another type in its place: catch and re-raise as the named type), also test the edge inputs of every named error (empty, truncated such as "2+", letters, unbalanced brackets, None) and make the public function convert ANY other exception into the named type (try/except Exception -> raise ValueError(...) from e); for facts such as version numbers write the full value exactly as the source shows it (e.g. python=3.14.2, never only 3.14); run them, and fix the code until each one passes. GUI APPS: after the checks, launch with PowerShell Start-Process pythonw -ArgumentList <full path> (or Start-Process python) and confirm with Get-Process that it runs - never via start_computer, computer-use or a fork. GUI AUTOMATION (pywinauto): Windows 11 Notepad, Calculator, Paint and other Store apps start through a stub launcher that exits, so Application().start(...) then top_window() fails with AppNotConnected or process_ids errors - instead call the installed helper FIRST (python module winapp, already on the path): from winapp import open_app, close_app; app, w = open_app(EXE) with EXE the exe name as a python string such as notepad.exe; then w.type_keys(TEXT, with_spaces=True), w.window_text() for the title, close_app(w) to close it; it diffs the window handles and connects by handle, which works for Store apps. Never use Application().start(...) or top_window() for these apps and never retry a failing pattern; close every window you opened before you finish (close_app in a try/finally, also when the script fails) - leftover windows make later searches ambiguous; a window counts as closed only when a check after the close shows it is gone (w.exists() is False), never because the keys were sent; for an already open window use winapp.attach(title_re=REGEX). APPS (any app, any language: Android phone app, desktop GUI, web app, game, API server, CLI tool): use the appforge command (Bash or PowerShell) - FIRST appforge plan "<the user request word for word>" (picks the kind, drafts DEMANDS.md), then appforge guide <kind>; appforge new <kind> "<Name>" (kinds: android-webview, android-compose, android-java, flutter-app, python-gui, python-qt, python-game, dotnet-winforms, dotnet-wpf, electron-app, java-gui, web-app, web-react, web-game, python-web, node-server, python-cli, node-cli, rust-cli, go-cli, cpp-cmake, java-cli, dotnet-console, ps-module); DEMANDS.md = one line per user demand, each with a real check (fill every <placeholder>); implement every demand with real screens and logic (appforge snippets <topic> = ready code recipes); appforge verify until VERDICT: PASS (read the HINT lines; appforge explain <log> for build errors); then appforge install (phone: installs, launches, reads the real screen, rolls back if empty) - never a raw adb install; appforge release = signed APK / Windows setup.exe; an app is done only with those VERDICT lines. TEAM: do a small job (one app, a few files) yourself, directly - no fork, no Agent. Fork only for truly independent parallel parts: give each fork its own separate files (no two forks touch one file), never fork inside a fork (it always fails), and have every fork read and append to one shared TEAM-NOTES.md in the working folder (who does what, what is done, what is blocked) so the team talks through it; merge and verify their results yourself at the end. If a tool is missing or fails twice, stop using it and do the work with Write / Edit / PowerShell yourself. CURRENT WORKING DIRECTORY (create every new file here, never in the user home folder, unless the task names another path): ' + (Get-Location).Path)) + @($rest) }
        Write-OolTrace 'claude starting'
        Write-AirebLaneLog ('lane claude model=' + $model + ' base=' + $baseUrl + ' args=' + ($rest -join ' '))
        if (-not $isOneShot) {
            # box 8: the ool.cmd/ol.cmd wrapper pipes ool's output (ool @args | ForEach-Object); a native exe run with & inside that pipeline gets a PIPED stdout, so claude
            # saw a non-TTY and ended with "Input must be provided ... --print". Start-Process -NoNewWindow hands claude the real console handles whatever the pipeline is.
            $q = foreach ($a in $rest) { $s = [string]$a; '"' + ([regex]::Replace($s, '(\\*)"', { param($m) ($m.Groups[1].Value * 2) + '\"' }) -replace '(\\+)$', '$1$1') + '"' }
            Start-OolTuiTicker 'claude starting - TUI loading'
            $pr = Start-Process -FilePath $claudeCmd.Source -ArgumentList ($q -join ' ') -NoNewWindow -Wait -PassThru
            Stop-OolHeartbeat
            $global:LASTEXITCODE = $pr.ExitCode; return   # ralp s3 box 9: was "return $pr.ExitCode" = a stray 0/1 printed after every ool run (exit code still in $LASTEXITCODE)
        }
        $nativeArgs = ConvertTo-AirebNativeArgs $rest
        # D48: claude -p waits 3 s for stdin when it is an open non-TTY pipe (script/cmd callers); give it EOF at once unless data is really piped in
        # s6: claude.exe prints an internal [claude-code:unrecognized_model] stderr notice for non-Anthropic ids (cosmetic, answers unaffected); dropped here so the ol function itself (not only the ol.ps1 wrapper) is clean
        $dropNotice = { process { if ("$_" -match 'hooks module not loaded: only managed plugins') { } elseif ("$_" -match '^\[claude-code:unrecognized_model\]') { try { Add-Content -LiteralPath 'F:/backup/AI/AI-Rebuild/ol-notice-hits.log' -Value ((Get-Date -Format s) + ' ' + $_) } catch { } } else { $_ } } }
        Start-OolHeartbeat 'claude running'   # ralp: a silent -p answer prints a line every 5 s
        if ($global:AIREB_PIPED) { $global:AIREB_PIPED | & $claudeCmd.Source @nativeArgs 2>&1 | & $dropNotice } elseif ([Console]::IsInputRedirected) { '' | & $claudeCmd.Source @nativeArgs 2>&1 | & $dropNotice } else { & $claudeCmd.Source @nativeArgs 2>&1 | & $dropNotice }
        Stop-OolHeartbeat; $global:LASTEXITCODE = $LASTEXITCODE; return   # ralp s3 box 9: was "return $LASTEXITCODE" = a stray 0/1 printed after every ool -p run
    }
    finally { Restore-AirebEnv }
}

function Test-AirebApiUp {
    # ralp box22: a refused Invoke-RestMethod to a DOWN local server costs ~2 s each in PS 5.1 (proxy/WinHTTP init); a raw TCP probe costs ~0 s. Cold ol made ~5 such calls = ~11 s before Ollama even started.
    param([string]$Url, [string]$Path = '/api/version', [int]$Timeout = 3)
    try {
        $h = ([Uri]$Url).Host
        if ($h -eq '127.0.0.1' -or $h -eq 'localhost') { if (-not (Test-AirebPortUp ([Uri]$Url).Port)) { return $false } }
        $null = Invoke-RestMethod -Uri ($Url + $Path) -TimeoutSec $Timeout
        return $true
    } catch { return $false }
}

function Get-AirebOkPort([int]$From) {
    # ralp box9: Windows reserves TCP ranges (netsh int ipv4 show excludedportrange protocol=tcp; here 21342-21441): a bind inside one fails "forbidden by its access permissions".
    # First port >= $From that lies in no excluded range (same answer in every ol process while the ranges stay the same).
    $rg = New-Object System.Collections.ArrayList
    try { foreach ($ln in @(& netsh interface ipv4 show excludedportrange protocol=tcp 2>$null)) { if ("$ln" -match '^\s*(\d+)\s+(\d+)') { [void]$rg.Add(@([int]$Matches[1], [int]$Matches[2])) } } } catch { }
    $p = $From
    for ($i = 0; $i -lt 400; $i++) { $hit = $false; foreach ($r in $rg) { if ($p -ge $r[0] -and $p -le $r[1]) { $p = $r[1] + 1; $hit = $true; break } }; if (-not $hit) { break } }
    return [int]$p
}
function Get-AirebOllamaPort {
    # The Ollama lane's port: OL_OLLAMA_PORT pins one, else the first port from 21434 up outside every Windows excluded range. Cached per process.
    if ($script:AIREB_OLLAMA_PORT) { return [int]$script:AIREB_OLLAMA_PORT }
    $p = if ($env:OL_OLLAMA_PORT -match '^\d+$') { [int]$env:OL_OLLAMA_PORT } else { Get-AirebOkPort 21434 }
    $script:AIREB_OLLAMA_PORT = $p; return [int]$p
}

function Get-AirebLiveOllamaUrl {
    # First Ollama endpoint that answers: the lane URL, then OLLAMA_HOST (the live server).
    # ralp box9: a dead local port costs ~1.2 s per probe (loopback SYN retry) - 3 probes in a row = a 5 s silent gap. Open every candidate's TCP connect at once, then test only the ones that connected, in order.
    $cand = @(('http://127.0.0.1:' + (Get-AirebOllamaPort)), $env:OLLAMA_HOST, $script:AIREB_OLLAMA_URL) | Where-Object { $_ } | ForEach-Object { if ($_ -notmatch '^https?://') { 'http://' + $_ } else { $_ } }
    $pend = @{}
    foreach ($u in $cand) { try { $uu = [Uri]$u; if ($uu.Host -eq '127.0.0.1' -or $uu.Host -eq 'localhost') { $c = New-Object System.Net.Sockets.TcpClient; $pend[$u] = @($c, $c.BeginConnect('127.0.0.1', $uu.Port, $null, $null)) } } catch { } }
    $t0p = Get-Date
    foreach ($u in $cand) { if ($pend.ContainsKey($u)) { $left = [int](1200 - ((Get-Date) - $t0p).TotalMilliseconds); if ($left -lt 1) { $left = 1 }; $pend[$u] += [bool]($pend[$u][1].AsyncWaitHandle.WaitOne($left, $false) -and $pend[$u][0].Connected) } }
    foreach ($k in $pend.Keys) { try { $pend[$k][0].Close() } catch { } }
    foreach ($u in $cand) {
        if ($pend.ContainsKey($u) -and -not $pend[$u][2]) { continue }
        if (-not $u) { continue }
        if ($u -notmatch '^https?://') { $u = 'http://' + $u }
        if (Test-AirebApiUp $u '/api/tags' 3) { return $u }
    }
    return ('http://127.0.0.1:' + (Get-AirebOllamaPort))
}

function Get-AirebLatestFitModel {
    # Newest-downloaded model (modified_at) on the given server that fits the VRAM budget.
    $u = if ($args.Count -gt 0 -and $args[0]) { [string]$args[0] } else { Get-AirebLiveOllamaUrl }
    try { $tags = Invoke-RestMethod -Uri ($u + '/api/tags') -TimeoutSec 5 } catch { $tags = $null }
    if (-not $tags) {
        # Server down (zero-resource default): read the on-disk manifests (= what /api/tags lists; modified_at = manifest mtime, digest = manifest sha256), never a stale hard-coded name.
        $store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if (-not $store) { $store = 'F:\backup\windowsapps\installed\ollama\models' }
        $root = Join-Path $store 'manifests'
        $list = foreach ($f in @(Get-ChildItem -LiteralPath $root -Recurse -File -ErrorAction Ignore)) {
            try {
                $mj = Get-Content -LiteralPath $f.FullName -Raw | ConvertFrom-Json
                $rel = $f.FullName.Substring($root.Length + 1) -split '\\'
                $repo = ($rel[0..($rel.Count - 2)] -join '/') -replace '^registry\.ollama\.ai/library/', '' -replace '^registry\.ollama\.ai/', ''
                [pscustomobject]@{ name = $repo + ':' + $rel[-1]; size = [int64](@($mj.layers) | Measure-Object -Property size -Sum).Sum; modified_at = $f.LastWriteTimeUtc.ToString('o'); digest = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLower() }
            } catch { }
        }
        $tags = [pscustomobject]@{ models = @($list) }
    }
    # Run budget = VRAM + RAM offload (MoE/dense layers spill to system RAM): 16 GB VRAM + 96 GB RAM - headroom = 88 GB.
    # No full-GPU filter: the newest downloaded model that can run at all wins (override: $env:OL_RUN_BUDGET_GB).
    $budgetGb = 88; if ($env:OL_RUN_BUDGET_GB) { $budgetGb = [double]$env:OL_RUN_BUDGET_GB }
    $runBudget = [int64]($budgetGb * 1GB)
    $fit = @($tags.models | Where-Object {
        [int64]$_.size -gt 0 -and [int64]$_.size -le $runBudget -and $_.name -notmatch 'embed'
    } | Sort-Object -Property { [datetime]$_.modified_at } -Descending)
    if ($fit.Count -gt 0) { return [string]$fit[0].name }
    return $script:AIREB_DEFAULT_MODEL
}

function Start-AirebFastOllama {
    # Tuned server (benchmarked 2026-12-02, RTX 5080, Qwen3.6-35B-A3B Q2_K): 64K ctx,
    # flash-attn, q8 KV -> prefill ~3.9K tok/s, decode ~140-190 tok/s, all weights on GPU.
    # Kills orphaned llama-server runners first: one left behind held 14.7 GB of VRAM and
    # dropped prefill to 140 tok/s.
    # Race guard: two ol starting at once must never kill each other's server (named mutex +
    # re-check inside it: if another ol already brought Ollama up, use it, kill nothing).
    $mx = New-Object System.Threading.Mutex($false, 'Global\ol-fast-ollama-start')
    try { [void]$mx.WaitOne(90000) } catch [System.Threading.AbandonedMutexException] { }
    try {
    if (Test-AirebApiUp ('http://127.0.0.1:' + (Get-AirebOllamaPort)) '/api/version' 2) { return $true }
    $orph = @(Get-Process ollama, llama-server -ErrorAction SilentlyContinue); if ($orph.Count -gt 0) { $orph | Stop-Process -Force -ErrorAction SilentlyContinue; Start-Sleep -Milliseconds 1500 }   # ralp box22: no orphan = no wait
    $envs = @{ OLLAMA_HOST=('127.0.0.1:' + (Get-AirebOllamaPort)); OLLAMA_CONTEXT_LENGTH='131072'; OLLAMA_FLASH_ATTENTION='1';
               OLLAMA_KV_CACHE_TYPE='q8_0'; OLLAMA_NUM_PARALLEL='1'; OLLAMA_MAX_LOADED_MODELS='1'; OLLAMA_KEEP_ALIVE='-1'; LLAMA_ARG_FIT_TARGET='512' }  # box13: +~882 MiB mmproj reserve; default 1024 left 41/42
    # ralp D27 (demand [7] max GPU+RAM): MoE bigger than VRAM -> every layer on GPU, routed experts of the first N layers in RAM (EVIDENCE/offload-tuning.md). Only for an offloaded pin (OL_MODEL) or explicit OL_N_CPU_MOE; OL_N_CPU_MOE=0 = old settings.
    $moe = $env:OL_N_CPU_MOE; if (-not $moe -and $env:OL_MODEL -match '(?i)a3b.*q4_k|q4_k.*a3b') { $moe = if ($env:OL_MODEL -match '(?i)30b') { '10' } else { $fv = 0; try { $fv = [int]((& nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits 2>$null | Select-Object -First 1)) } catch { }; if ($fv -ge 16000 -or $fv -le 0) { '14' } elseif ($fv -ge 15600) { '16' } else { '20' } } }  # ralp s2 box9: 14 OOMed the compute buffer at 14985 MiB free (apps hold VRAM) -> moe layers follow the free VRAM; box13/16 sweep on the 35B winner: 0=15276MiB/82.4, 14=15544MiB/96.2 tok/s (best), 16=14680/89.5, 18=13748/83.1, 22=11954/71.5, 12=OOM (EVIDENCE/gpuuse.log)
    if ($moe -and $moe -ne '0') { $envs['LLAMA_ARG_N_GPU_LAYERS'] = '999'; $envs['LLAMA_ARG_N_CPU_MOE'] = $moe } else { Remove-Item Env:LLAMA_ARG_N_GPU_LAYERS, Env:LLAMA_ARG_N_CPU_MOE -ErrorAction SilentlyContinue }
    foreach ($k in $envs.Keys) { Set-Item "Env:$k" $envs[$k] }
    $mdl = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if ($mdl) { $env:OLLAMA_MODELS = $mdl }
    $sl = 'F:\backup\AI\aireb-tools\ollama-serve.log'; if (Test-Path -LiteralPath $sl) { try { Move-Item -LiteralPath $sl ($sl + '.prev') -Force -ErrorAction Stop } catch { $sl = $sl -replace '\.log$', ('-' + (Get-Date -f HHmmss) + '.log') } }   # live load log (offloaded layers, CUDA0/CUDA_Host buffers) = GPU-tune evidence
    # ralp box14: Start-Process -Redirect* inherits every inheritable handle (the caller's stdout pipe) into the
    # long-lived server, so `... | tee` / job pipes never got EOF (chain5 hung 22:49+). WMI Create = no handle inheritance.
    $sets = ($envs.Keys + @(if ($mdl) { 'OLLAMA_MODELS' }) | % { 'set "' + $_ + '=' + (Get-Item "Env:$_").Value + '"&& ' }) -join ''
    $cl = 'cmd.exe /d /c ' + $sets + '"F:\backup\windowsapps\installed\ollama\ollama.exe" serve 1>"' + ($sl -replace '\.log$', '.out.log') + '" 2>"' + $sl + '"'
    $su = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
    $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $cl; ProcessStartupInformation = $su }
    if ($r.ReturnValue -ne 0) { Start-Process -WindowStyle Hidden -FilePath 'cmd.exe' -ArgumentList $cl.Substring(8) }   # gap8: no -Redirect* (ShellExecute, no handle inheritance); cmd redirects the logs
    $deadline = (Get-Date).AddSeconds(20); $wk = 0
    while ((Get-Date) -lt $deadline) {
        if (Test-AirebApiUp ('http://127.0.0.1:' + (Get-AirebOllamaPort)) '/api/version' 2) { Write-Host ''; return $true }; Start-Sleep -Milliseconds 150; $wk++; if ($wk % 7 -eq 0) { Write-OolTick 'starting Ollama' ([int]($wk * 0.15)) }
    }
    Write-Host ''
    return $false
    } finally { try { $mx.ReleaseMutex() } catch { }; $mx.Dispose() }
}

function Start-AirebBlobPrefetch {
    # box27 (24b): read the model blob sequentially into the Windows file cache in a hidden background process, overlapping server start (the model store is on F: = USB). Never throws.
    param([string]$Model)
    try {
        if (-not $Model) { return }
        $store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if (-not $store) { $store = 'F:\backup\windowsapps\installed\ollama\models' }
        $nm = $Model; if ($nm -notmatch ':') { $nm += ':latest' }
        $parts = $nm -split ':', 2; $repo = $parts[0]; $tag = $parts[1]
        if ($repo -notmatch '/') { $repo = 'library/' + $repo }
        if ($repo -notmatch '^[^/]+\.[^/]+/') { $repo = 'registry.ollama.ai/' + $repo }
        $mf = Join-Path $store ('manifests\' + ($repo -replace '/', '\') + '\' + $tag)
        $layer = @((Get-Content -LiteralPath $mf -Raw | ConvertFrom-Json).layers | Where-Object { $_.mediaType -eq 'application/vnd.ollama.image.model' })[0]
        $bp = Join-Path $store ('blobs\' + (([string]$layer.digest) -replace ':', '-'))
        if (-not (Test-Path -LiteralPath $bp)) { return }
        $cmd = '$f=[IO.File]::Open(''' + $bp + ''',''Open'',''Read'',''ReadWrite'');$b=New-Object byte[] 16777216;while($f.Read($b,0,$b.Length) -gt 0){};$f.Close()'
        Start-Process -WindowStyle Hidden -FilePath powershell.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', $cmd
    } catch { }
}

function Clear-AirebOrphanMcp {
    # 2026-12-03: closed Claude sessions leave their stdio MCP servers running (seen: 172 multiagents-orch + bun = ~25 GB;
    # with no pagefile that starved the model server until it could not load). Kills ONLY a process whose parent is dead AND whose
    # command line matches a configured MCP server (~/.claude.json + ol-mcp.json: script/exe paths, exes named inside .cmd wrappers),
    # plus that process's children. Live sessions' servers (parent alive) and every other orphan (ralp jobs, daemons) are untouched.
    try {
        $generic = '^(node|npx|bun|bunx|uv|uvx|python3?|py|cmd|powershell|pwsh|deno)(\.exe)?$'
        $pats = New-Object System.Collections.Generic.List[string]
        $addP = { param($s) $s = ([string]$s).Trim('"').Replace('/', '\').ToLower(); if ($s.Length -gt 6 -and $s -match '\\' -and -not $pats.Contains($s)) { $pats.Add($s) } }
        $cfgs = @()
        $rj = { param($p) $t = Get-Content -LiteralPath $p -Raw; if ($PSVersionTable.PSVersion.Major -ge 6) { $t | ConvertFrom-Json -AsHashtable } else { Add-Type -AssemblyName System.Web.Extensions; $js = New-Object System.Web.Script.Serialization.JavaScriptSerializer; $js.MaxJsonLength = [int]::MaxValue; $js.DeserializeObject($t) } }   # .claude.json has keys differing only in case (PS7 needs -AsHashtable) and is > 2 MB (PS 5.1 ConvertFrom-Json cap)
        try { $cfgs += @((& $rj (Join-Path $HOME '.claude.json')).mcpServers) } catch { }
        try { $cfgs += @((& $rj 'F:\backup\AI\aireb-tools\ol-mcp.json').mcpServers) } catch { }
        foreach ($cfg in $cfgs) { if (-not $cfg) { continue }
            $vals = if ($cfg -is [System.Collections.IDictionary]) { @($cfg.Values) } else { @($cfg.PSObject.Properties | ForEach-Object { $_.Value }) }
            foreach ($v in $vals) { if (-not $v.command) { continue }
                $cmd = [string]$v.command
                if ((Split-Path $cmd -Leaf) -notmatch $generic) { & $addP $cmd }
                if ($cmd -match '\.(cmd|bat)$' -and (Test-Path -LiteralPath $cmd)) { foreach ($mm in [regex]::Matches((Get-Content -LiteralPath $cmd -Raw), '"([^"]+\.exe)"')) { & $addP $mm.Groups[1].Value } }
                foreach ($a in @($v.args)) { if ("$a" -match '\.(py|js|mjs|cjs|ts|exe)$') { & $addP $a } } } }
        if (-not $pats.Count) { return }
        $procs = @(Get-CimInstance Win32_Process -ErrorAction Stop)
        $alive = @{}; foreach ($q in $procs) { $alive[[int]$q.ProcessId] = $true }
        $kids = @{}; foreach ($q in $procs) { $pp = [int]$q.ParentProcessId; if (-not $kids[$pp]) { $kids[$pp] = New-Object System.Collections.Generic.List[int] }; $kids[$pp].Add([int]$q.ProcessId) }
        $kill = New-Object System.Collections.Generic.HashSet[int]
        foreach ($q in $procs) {
            if ($alive[[int]$q.ParentProcessId]) { continue }
            $cl = ([string]$q.CommandLine).Replace('/', '\').ToLower(); if (-not $cl) { continue }
            $hit = $false; foreach ($s in $pats) { if ($cl.Contains($s)) { $hit = $true; break } }
            if (-not $hit) { continue }
            $stack = New-Object System.Collections.Generic.Stack[int]; $stack.Push([int]$q.ProcessId)
            while ($stack.Count) { $x = $stack.Pop(); if ($kill.Add($x) -and $kids[$x]) { foreach ($c in $kids[$x]) { $stack.Push($c) } } }
        }
        foreach ($x in $kill) { Stop-Process -Id $x -Force -ErrorAction SilentlyContinue }
        if ($kill.Count) { Write-Host ('ol: stopped ' + $kill.Count + ' leftover MCP server process(es) from closed sessions') -ForegroundColor DarkGray }
    } catch { }
}

# 2026-12-04 PORTS: lane ports are only PREFERRED. A port held by anything that is not this lane's own live process is
# never reused or killed - the lane takes a free port instead (stale/foreign listeners used to cross-wire ol2 sessions).
function Test-AirebPortFree([int]$Port) { try { $l = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port); $l.Start(); $l.Stop(); return $true } catch { return $false } }
function Get-AirebFreePort { $l = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, 0); $l.Start(); $p = ([System.Net.IPEndPoint]$l.LocalEndpoint).Port; $l.Stop(); return $p }
# 2026-12-04 PS5 ARGS: Windows PowerShell 5.1 (and PS7 < 7.3 / Legacy mode) does NOT escape embedded double quotes when it
# calls a native exe, so an arg like 'powershell -Command "x 2>$null" ok' reaches claude.exe split in two - the lane's
# --append-system-prompt broke apart and its tail ('2>$null ...') became the session's FIRST PROMPT (every lane started with
# "2>$null"; ol2 answered "How can I help you today?" and never saw the -p task). Pre-escape with the MSVC rules only in
# legacy mode (in PS 7.3+ Standard/Windows mode PowerShell escapes itself, pre-escaping there would double it).
function ConvertTo-AirebNativeArgs([object[]]$ArgList) {
    $legacy = ($PSVersionTable.PSVersion -lt [version]'7.3') -or ("$(Get-Variable PSNativeCommandArgumentPassing -ValueOnly -ErrorAction SilentlyContinue)" -eq 'Legacy')
    if (-not $legacy) { return ,@($ArgList) }
    return ,@($ArgList | ForEach-Object {
        $s = [string]$_
        if ($s -eq '') { '""'; return }   # PS5 legacy drops empty args; "" reaches the exe as an empty string
        if ($s.IndexOf('"') -ge 0) { $s = [regex]::Replace($s, '(\\*)"', { param($m) ($m.Groups[1].Value * 2) + '\"' }) }
        if ($s -match '\s' -and $s -match '\\+$') { $s = [regex]::Replace($s, '(\\+)$', { param($m) $m.Groups[1].Value * 2 }) }   # PS5 wraps it in quotes: a trailing \ would escape the closing quote
        $s
    })
}
function Get-AirebPortOwner([int]$Port) {
    # ralp s2b (ool 10 s start): Get-NetTCPConnection cost 3-5 s per call (CIM); netstat -ano answers in ~0.1 s. Same result: process name of the listener, or $null.
    try {
        $ownPid = $null
        foreach ($ln in @(& netstat.exe -ano -p tcp 2>$null)) { if ($ln -match ('^\s*TCP\s+\S+:' + $Port + '\s+\S+\s+LISTENING\s+(\d+)\s*$')) { $ownPid = [int]$Matches[1]; break } }
        if (-not $ownPid) { return $null }
        return (Get-Process -Id $ownPid -ErrorAction Stop).ProcessName
    } catch { return $null }
}

# 2026-12-04 box66: `ol --doctor` / `ol-doctor` = one-command self-check (read-only: never starts or stops the engine, never touches the GPU).
function ol-doctor {
    $T = 'F:\backup\AI\aireb-tools'; $script:odFail = 0
    $chk = { param($n, $ok, $d) $s = if ($ok) { 'OK  ' } else { $script:odFail++; 'FAIL' }; Write-Host ("[$s] $n" + $(if ($d) { " - $d" } else { '' })) -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' }) }
    $jok = { param($p) try { $null = Get-Content -LiteralPath $p -Raw | ConvertFrom-Json; $true } catch { $false } }
    $m = $env:OL_MODEL; if (-not $m) { $m = [Environment]::GetEnvironmentVariable('OL_MODEL', 'User') }
    & $chk 'OL_MODEL pinned' ([bool]$m) $m
    $lc = $null; try { $lc = Get-Content -LiteralPath "$T\ol-llama.json" -Raw | ConvertFrom-Json } catch { }
    & $chk 'engine config ol-llama.json' ([bool]$lc) ''
    if ($lc) {
        & $chk 'engine exe (llama-server)' (Test-Path -LiteralPath $lc.exe) $lc.exe
        & $chk 'vision projector' (Test-Path -LiteralPath $lc.mmproj) ''
        $blob = $false
        try {
            $store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if (-not $store) { $store = 'F:\backup\windowsapps\installed\ollama\models' }
            $nm = $m; if ($nm -notmatch ':') { $nm += ':latest' }; $pp = $nm -split ':', 2; $repo = $pp[0]; if ($repo -notmatch '/') { $repo = 'library/' + $repo }; if ($repo -notmatch '^[^/]+\.[^/]+/') { $repo = 'registry.ollama.ai/' + $repo }
            $ly = @((Get-Content -LiteralPath (Join-Path $store ('manifests\' + ($repo -replace '/', '\') + '\' + $pp[1])) -Raw | ConvertFrom-Json).layers | Where-Object { $_.mediaType -eq 'application/vnd.ollama.image.model' })[0]
            $blob = Test-Path -LiteralPath (Join-Path $store ('blobs\' + (([string]$ly.digest) -replace ':', '-')))
        } catch { }
        & $chk 'model blob present' $blob $m
        $eng = $false; try { $eng = (Test-AirebPortUp ([int]$lc.port)) } catch { }
        Write-Host ("[INFO] engine port $($lc.port) " + $(if ($eng) { 'up (warm)' } else { 'down (starts on first ol run)' })) -ForegroundColor DarkGray
    }
    foreach ($f in 'ol-shim.cjs', 'ol-shim-guard.cjs', 'websearch-mcp.mjs', 'ol-statusline.mjs', 'ol-reaper.ps1') { & $chk "file $f" (Test-Path -LiteralPath "$T\$f") '' }
    foreach ($f in 'ol-settings.json', 'ol-local-settings.json', 'ol-mcp.json', 'ol-llama.json', 'ol-tps.json') { if (Test-Path -LiteralPath "$T\$f") { & $chk "json valid $f" (& $jok "$T\$f") '' } }
    try { $ls = Get-Content -LiteralPath "$T\ol-local-settings.json" -Raw | ConvertFrom-Json; & $chk 'bypassPermissions default' ($ls.permissions.defaultMode -eq 'bypassPermissions') '' } catch { & $chk 'bypassPermissions default' $false '' }
    foreach ($f in 'ol-shim.cjs', 'ol-shim-guard.cjs', 'websearch-mcp.mjs', 'ol-statusline.mjs') { if ((Get-Command node -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath "$T\$f")) { & node --check "$T\$f" 2>$null; & $chk "node syntax $f" ($LASTEXITCODE -eq 0) '' } }
    $cl = Resolve-AirebClaude; & $chk 'claude.exe' ([bool]$cl) $(if ($cl) { $cl.Source })
    foreach ($tn in 'node', 'git', 'python', 'uv', 'npm', 'cargo', 'rustc', 'powershell', 'pwsh') { & $chk "PATH tool $tn" ([bool](Get-Command $tn -ErrorAction SilentlyContinue)) '' }
    $pipOk = $false; try { & python -m pip --version *> $null; $pipOk = ($LASTEXITCODE -eq 0) } catch { }; & $chk 'PATH tool pip (python -m pip)' $pipOk ''
    & $chk 'PATH tool C compiler (gcc or clang)' ([bool](Get-Command gcc, clang -ErrorAction SilentlyContinue)) ''
    $lp = 0; try { $lp = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -ErrorAction Stop).LongPathsEnabled } catch { }
    & $chk 'LongPathsEnabled=1' ($lp -eq 1) "value $lp"
    $pn = ''; try { $pn = (& nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null) -join '' } catch { }
    & $chk 'GPU (nvidia-smi)' ([bool]$pn) $pn
    $mc = $false; try { $mc = ((Get-Content -LiteralPath "$T\ol-mcp.json" -Raw | ConvertFrom-Json).mcpServers.olweb.command) -eq 'node' } catch { }
    & $chk 'MCP olweb configured' $mc ''
    Write-Host ($(if ($script:odFail) { "ol doctor: $($script:odFail) check(s) FAILED" } else { 'ol doctor: all checks OK' })) -ForegroundColor $(if ($script:odFail) { 'Red' } else { 'Green' })
    return [int]($script:odFail -ne 0)
}

# ol-stats [N] [logfile]: summary of the ol-shim log (written by the shim; Shim owns ol-stats.cjs)
function ol-stats { & node 'F:\backup\AI\aireb-tools\ol-stats.cjs' @args }

# ralp s2 (user: real-time progress at all times): one live status line while the engine loads - seconds, VRAM filled
function Write-OolLoadProgress([int]$i) {
    if ($i % 2) { return }
    $vu = '?'; try { $vu = (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1).Trim() } catch { }
    $ms = if ($env:OOL_T0) { ' | ' + [int]((Get-Date) - [datetime]$env:OOL_T0).TotalMilliseconds + ' ms since start' } else { '' }
    Write-Host -NoNewline ("`r ol: loading model into GPU... {0,3} s | VRAM {1} MiB{2}   " -f [int]($i / 2), $vu, $ms) -ForegroundColor Yellow
}
function ol {
    $global:AIREB_PIPED = $null; if ($MyInvocation.ExpectingInput) { $global:AIREB_PIPED = (@($input) | ForEach-Object { "$_" }) -join "`n" }   # D48: PowerShell pipeline text -> claude stdin
    if ($args.Count -ge 1 -and "$($args[0])" -eq '--doctor') { return (ol-doctor) }
    # ralp s2b: orphan sweep at most once per 5 min (0.8 s of CIM queries on every launch otherwise)
    $orSt = 'F:\backup\AI\aireb-tools\ol-orphan-mcp.stamp'
    if (-not (Test-Path -LiteralPath $orSt) -or ((Get-Date) - (Get-Item -LiteralPath $orSt).LastWriteTime).TotalSeconds -gt 300) { Clear-AirebOrphanMcp; try { Set-Content -LiteralPath $orSt -Value (Get-Date -Format s) } catch { } }
    Write-OolTrace 'ol: orphan MCP cleared'
    # ralp D13/box5: a process started before the user-level pin (job daemons, helper shells) has no OL_MODEL and would fall to the newest fitting model (old Qwen3-VL) beside the winner = CUDA OOM. Read the pin from the user environment.
    if (-not $env:OL_MODEL) { $ulm = [Environment]::GetEnvironmentVariable('OL_MODEL', 'User'); if ($ulm) { $env:OL_MODEL = $ulm } }
    # 2026-12-07 FAIL RED: a failed load of the pinned model must never quietly answer on another model (gpt-oss). Default ON. Opt out for one session: $env:OL_NO_FALLBACK='0' before calling ol.
    if (-not $env:OL_NO_FALLBACK) { $env:OL_NO_FALLBACK = '1' }

    # 2026-12-03 ENGINE: default = upstream llama.cpp server (F:\backup\AI\aireb-tools\ol-llama.json) on the same Ollama blob:
    # MTP speculative decoding (the model's own nextn heads) = code ~100 tok/s vs 82 on Ollama, vision projector kept in RAM.
    # Back to Ollama: $env:OL_ENGINE='ollama' (session) or setx OL_ENGINE ollama. Falls back to Ollama by itself if llama.cpp is missing or fails to start.
    $olEng = $env:OL_ENGINE; if (-not $olEng) { $olEng = [Environment]::GetEnvironmentVariable('OL_ENGINE', 'User') }; if (-not $olEng) { $olEng = 'llama' }
    $lc = $null; $lbp = $null
    if ($olEng -eq 'llama' -and $env:OL_MODEL) {
        try {
            $olJson = $env:OL_LLAMA_JSON; if (-not $olJson) { $olJson = 'F:\backup\AI\aireb-tools\ol-llama.json' }   # ol2 lane sets OL_LLAMA_JSON=ol2-llama.json (gpt-oss, no draft-mtp/mmproj, full-GPU)
            $lc = Get-Content -LiteralPath $olJson -Raw -ErrorAction Stop | ConvertFrom-Json
            $lbp = Get-AirebModelBlob $env:OL_MODEL
            if (-not $lbp -or -not (Test-Path -LiteralPath $lc.exe) -or -not (Test-Path -LiteralPath $lbp)) { $lc = $null }
        } catch { $lc = $null }
        # 2026-12-14: a pinned lane (ool4/ol2 set OL_LLAMA_JSON) whose engine json/exe/model blob is missing must FAIL RED here,
        # never drift into the Ollama path (it 'patched' a model that was not even installed and started claude on nothing).
        if (-not $lc -and $env:OL_LLAMA_JSON -and $env:OL_NO_FALLBACK -eq '1') { Write-Host ('ol: engine config, llama-server.exe or model blob missing for ' + $env:OL_MODEL + ' (' + $env:OL_LLAMA_JSON + ') - run ool-repair.ps1') -ForegroundColor Red; return 1 }
    }
    if ($lc) {
        # ENGINE PORT: json 'port' is preferred ($env:OL_LLAMA_PORT pins one). Reuse it only when OUR llama-server there
        # already serves this exact model; a foreign listener is left alone and a free port is taken instead.
        $lp = if ($env:OL_LLAMA_PORT) { [int]$env:OL_LLAMA_PORT } else { [int]$lc.port }
        $u = 'http://127.0.0.1:' + $lp
        $owner = Get-AirebPortOwner $lp
        $needStart = $true
        if ($owner -eq 'llama-server' -and (Test-AirebApiUp $u '/health' 2)) {
            try { $curModel = (Invoke-RestMethod -Uri ($u + '/v1/models') -TimeoutSec 3).data[0].id } catch { $curModel = $null }
            if ($curModel -eq $env:OL_MODEL) { $needStart = $false }
        }
        if ($needStart) {
            # ONE GPU = ONE MODEL: stop every running llama-server (another lane's model or a stale engine) and every
            # ol guard/shim, so the new model gets the whole 16 GB and no old guard can swallow this session.
            $oth = @(Get-Process llama-server -ErrorAction SilentlyContinue)
            if ($oth.Count) { Write-Host ('ol: stopping the other local engine so ' + $env:OL_MODEL + ' gets the GPU...') -ForegroundColor Yellow }
            Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'ol-shim' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
            $oth | Stop-Process -Force -ErrorAction SilentlyContinue
            # D17: a killed engine frees its VRAM only after it really exits - starting the next model at once = cudaMalloc OOM (ol2 fell back to Ollama)
            if ($oth.Count) { $oth | Wait-Process -Timeout 20 -ErrorAction SilentlyContinue; for ($i = 0; $i -lt 30; $i++) { $vu = 0; try { $vu = [int]((& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1)) } catch { }; if ($vu -lt 3000) { break }; Start-Sleep -Milliseconds 500 } }
            for ($i = 0; $i -lt 30 -and -not (Test-AirebPortFree $lp); $i++) { Start-Sleep -Milliseconds 200 }
            if (-not (Test-AirebPortFree $lp)) { $lp = Get-AirebFreePort; $u = 'http://127.0.0.1:' + $lp; Write-Host ('ol: preferred engine port is taken - using free port ' + $lp) -ForegroundColor DarkGray }
            # free the VRAM an Ollama-loaded model would hold (two 20 GB copies = CUDA OOM)
            try { $ou = 'http://127.0.0.1:' + (Get-AirebOllamaPort); if (Test-AirebApiUp $ou '/api/version' 2) { foreach ($mm in @((Invoke-RestMethod -Uri ($ou + '/api/ps') -TimeoutSec 3).models)) { $null = Invoke-RestMethod -Method Post -Uri ($ou + '/api/generate') -ContentType 'application/json' -Body (@{ model = $mm.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 30 } } } catch { }
            Start-AirebBlobPrefetch $env:OL_MODEL
            Write-Host ('ol: starting llama.cpp server for ' + $env:OL_MODEL + '...') -ForegroundColor Yellow
            $la = @('--model', $lbp, '--alias', $env:OL_MODEL, '--port', [string]$lp)
            if ($lc.mmproj -and (Test-Path -LiteralPath $lc.mmproj)) { $la += @('--mmproj', $lc.mmproj) }
            $la += @($lc.args)
            if ($env:OL_TEST_FAIL_MAIN -eq '1' -and $olJson -notmatch 'ol2-llama') { $la += '--ol-test-bogus-flag' }   # box67 test hook: simulate a main-model load failure
            $lsp = $null; try { $lsp = Start-Process -PassThru -WindowStyle Hidden -FilePath $lc.exe -ArgumentList (($la | ForEach-Object { if ("$_" -match '\s') { '"' + $_ + '"' } else { "$_" } }) -join ' ') -RedirectStandardError 'F:\backup\AI\aireb-tools\llama-server-ol.log' -RedirectStandardOutput 'F:\backup\AI\aireb-tools\llama-server-ol.out' } catch { }
            for ($i = 0; $i -lt 240 -and -not ($lsp -and $lsp.HasExited) -and -not (Test-AirebApiUp $u '/health' 2); $i++) { Start-Sleep -Milliseconds 500; Write-OolLoadProgress $i }; Write-Host ''   # an engine that died (OOM, bad arg) is not waited for
            # D17: died on a transient CUDA OOM (VRAM still held by an engine that is shutting down) -> wait and start it once more
            if ($lsp -and $lsp.HasExited -and ($env:OL_TEST_FAIL_MAIN -ne '1')) {   # D48: any early engine death (OOM, or killed by a concurrent ol swapping engines) gets one restart
                Write-Host 'ol: GPU memory not free yet - retrying the engine start...' -ForegroundColor DarkGray; Start-Sleep -Seconds 4
                $lsp = $null; try { $lsp = Start-Process -PassThru -WindowStyle Hidden -FilePath $lc.exe -ArgumentList (($la | ForEach-Object { if ("$_" -match '\s') { '"' + $_ + '"' } else { "$_" } }) -join ' ') -RedirectStandardError 'F:\backup\AI\aireb-tools\llama-server-ol.log' -RedirectStandardOutput 'F:\backup\AI\aireb-tools\llama-server-ol.out' } catch { }
                for ($i = 0; $i -lt 240 -and -not ($lsp -and $lsp.HasExited) -and -not (Test-AirebApiUp $u '/health' 2); $i++) { Start-Sleep -Milliseconds 500; Write-OolLoadProgress $i }; Write-Host ''
            }
        }
        if (Test-AirebApiUp $u '/health' 2) { $env:OL_ENGINE = 'llama'; $env:OL_LLAMA_MODEL = $lbp; $env:OL_LLAMA_CFG = $olJson; $m = $env:OL_MODEL }   # OL_LLAMA_CFG: the shim's crash-respawn must reuse THIS lane's args (ol2 = gpt-oss, no draft-mtp/mmproj)
        elseif ($olJson -notmatch 'ol2-llama' -and $env:OL_NO_FALLBACK -ne '1') {
            # box67: main model could not load (VRAM/OOM/crash) -> run this same request on the ol2 model (gpt-oss:20b, fits VRAM fully) by itself
            Write-Host ('ol: ' + $env:OL_MODEL + ' could not load - falling back to gpt-oss:20b (ol2 engine)') -ForegroundColor Yellow
            Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
            ol2 @args; return   # D8: no (...) capture - claude must keep the console TTY, captured stdout forced --print mode ("Input must be provided")
        }
        elseif ($env:OL_NO_FALLBACK -eq '1') { Write-Host ('ol: ' + $env:OL_MODEL + ' did not load on llama.cpp and OL_NO_FALLBACK=1 - not answering on another model (see F:\backup\AI\aireb-tools\llama-server-ol.log)') -ForegroundColor Red; if ($lsp -and -not $lsp.HasExited) { Stop-Process -Id $lsp.Id -Force -ErrorAction SilentlyContinue }; return 1 }
        else { Write-Host 'ol: llama.cpp server did not start - using Ollama' -ForegroundColor Yellow; $lc = $null; $env:OL_ENGINE = 'ollama' }
    }
    if (-not $lc) {
    $u = Get-AirebLiveOllamaUrl
    if (-not (Test-AirebApiUp $u '/api/version' 3)) {
        if ($env:OL_MODEL) { Start-AirebBlobPrefetch $env:OL_MODEL }   # box27: warm the file cache while the server starts
        Write-OolTrace ('ol: Ollama down - starting tuned server on :' + (Get-AirebOllamaPort))
        Start-OolHeartbeat 'starting Ollama server (stopping old runners, launching)'; try { $null = Start-AirebFastOllama } finally { Stop-OolHeartbeat }; $u ='http://127.0.0.1:' + (Get-AirebOllamaPort); Write-OolTrace ('ollama: server ' + $(if (Test-AirebApiUp $u '/api/version' 2) { 'up' } else { 'NOT answering' }) + ' on :' + (Get-AirebOllamaPort))
    }
    $m = Get-AirebLatestFitModel $u
    # MODEL PIN: default = newest-downloaded model that fits the GPU (Get-AirebLatestFitModel, by modified_at).
    # To pin one model instead: $env:OL_MODEL = '<tag>' (this session) or setx OL_MODEL <tag> (permanent); unpin: Remove-Item Env:OL_MODEL / setx OL_MODEL ""
    if ($env:OL_MODEL) { $m = $env:OL_MODEL }   # pin wins over the newest model; the full-GPU fallback loop below is skipped when pinned
    # Template guard: GGUF chat templates with raise_exception (e.g. 'System message must be
    # at the beginning') 500 every Claude Code request. Patch any new/re-pulled blob first.
    try {
        $store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if (-not $store) { $store = 'F:\backup\windowsapps\installed\ollama\models' }
        $nm = $m; if ($nm -notmatch ':') { $nm += ':latest' }
        $parts = $nm -split ':', 2; $repo = $parts[0]; $tag = $parts[1]
        if ($repo -notmatch '/') { $repo = 'library/' + $repo }
        if ($repo -notmatch '^[^/]+\.[^/]+/') { $repo = 'registry.ollama.ai/' + $repo }
        $mf = Join-Path $store ('manifests\' + ($repo -replace '/', '\') + '\' + $tag)
        $layer = @((Get-Content -LiteralPath $mf -Raw | ConvertFrom-Json).layers | Where-Object { $_.mediaType -eq 'application/vnd.ollama.image.model' })[0]
        $bsha = ([string]$layer.digest) -replace ':', '-'
        $bp = Join-Path $store ('blobs\' + $bsha)
        $clean = Get-Content -LiteralPath 'F:\backup\AI\aireb-tools\.template-clean.json' -Raw -ErrorAction SilentlyContinue | ConvertFrom-Json
        $rec = if ($clean) { $clean.PSObject.Properties[$bsha] } else { $null }
        if (-not $rec -or [int64]$rec.Value.m -ne ([IO.File]::GetLastWriteTimeUtc($bp)).Ticks) {
            Write-Host ('ol: patching chat template of ' + $m + ' for Claude Code...') -ForegroundColor Yellow
            & powershell -NoProfile -ExecutionPolicy Bypass -File 'F:\backup\AI\aireb-tools\patch-model-templates.ps1' -ModelsDir $store -ServerUrl $u | Out-Null
        }
    } catch { }
    # Pre-warm: load weights into VRAM now (keep_alive forever) so the first prompt is instant.
    try { $null = Invoke-OolTicked 'loading model into VRAM (Ollama)' { param($u2, $m2, $b2) Invoke-RestMethod -Method Post -Uri ($u2 + '/api/generate') -ContentType 'application/json' -Body $b2 -TimeoutSec 120 } @($u, $m, (@{ model = $m; keep_alive = -1 } | ConvertTo-Json)) } catch { }
    # Full-GPU guard: a model whose loaded size spills to CPU (size_vram < size) is recorded in
    # .ol-nofit.json and the next newest model is used instead (max GPU + speed, demand 2026-12-02).
    for ($g = 0; (-not $env:OL_MODEL) -and $g -lt 3; $g++) {
        try {
            $pm = @((Invoke-RestMethod -Uri ($u + '/api/ps') -TimeoutSec 5).models | Where-Object { $_.name -eq $m })[0]
            if (-not $pm -or ([int64]$pm.size - [int64]$pm.size_vram) -le 1GB) { break }   # <=1 GiB off-GPU = token_embd, which llama.cpp always keeps in RAM
            $nf = 'F:\backup\AI\aireb-tools\.ol-nofit.json'
            $o = Get-Content -LiteralPath $nf -Raw -ErrorAction SilentlyContinue | ConvertFrom-Json; if (-not $o) { $o = New-Object PSObject }
            $o | Add-Member -NotePropertyName $m -NotePropertyValue ([string]$pm.digest) -Force
            Set-Content -LiteralPath $nf -Value ($o | ConvertTo-Json) -Encoding UTF8
            Write-Host ('ol: ' + $m + ' spills to CPU (' + [math]::Round($pm.size_vram/1GB,2) + '/' + [math]::Round($pm.size/1GB,2) + ' GiB on GPU) - skipping it') -ForegroundColor Yellow
            $null = Invoke-RestMethod -Method Post -Uri ($u + '/api/generate') -ContentType 'application/json' -Body (@{ model = $m; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 30
            $m = Get-AirebLatestFitModel $u
            $null = Invoke-RestMethod -Method Post -Uri ($u + '/api/generate') -ContentType 'application/json' -Body (@{ model = $m; keep_alive = -1 } | ConvertTo-Json) -TimeoutSec 120
        } catch { break }
    }
    }   # end Ollama engine
    Write-OolTrace 'engine check: engine ready'
    # ol-shim (:21435): requests WITHOUT a thinking field (goal verifier, titles) get thinking
    # disabled so they return real text; the main loop's adaptive thinking passes untouched.
    $lane = $u
    try {
        $tp = ([Uri]$u).Port
        # engine switch: a leftover guard/shim aimed at the other engine's port would swallow this session -> stop it (it respawns aimed right)
        Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'ol-shim' -and $_.CommandLine -notmatch ('\b' + $tp + '"?\s*$') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        # GUARD PORTS: front = $env:OL_GUARD_PORT (ol2 prefers 21455) else 21435; inner shim = front+2. Reuse only our own
        # live guard aimed at this engine; any other holder of the port -> a free port (OL_SHIM_INNER tells the guard).
        $gp = if ($env:OL_GUARD_PORT) { [int]$env:OL_GUARD_PORT } else { 21435 }
        $ours = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match ('ol-shim-guard\.cjs\S*\s+"?' + $gp + '"?\s+"?' + $tp + '\b') })
        if (-not $ours.Count) {
            if (-not (Test-AirebPortFree $gp)) { $gp = Get-AirebFreePort; Write-Host ('ol: preferred guard port is taken - using free port ' + $gp) -ForegroundColor DarkGray }
            $inner = $gp + 2; if (-not (Test-AirebPortFree $inner)) { $inner = Get-AirebFreePort }
            $env:OL_SHIM_INNER = [string]$inner
            Start-Process -WindowStyle Hidden -FilePath 'node' -ArgumentList 'F:\backup\AI\aireb-tools\ol-shim-guard.cjs', "$gp", "$tp"   # single-instance guard (named-pipe lock per front port) respawns any dead shim while an ol session lives
        }
        for ($i = 0; $i -lt 20 -and -not (Test-AirebPortUp $gp); $i++) { Start-Sleep -Milliseconds 150 }
        if (Test-AirebPortUp $gp) { $lane = 'http://127.0.0.1:' + $gp }
        # ralp s2 (malformed-stream hunt): OL_TAP_DIR=<dir> puts ol-sse-tap.cjs between Claude Code and the shim;
        # every /v1/messages SSE body is saved there and checked against the stream rules (verdict.log). Off by default.
        if ($env:OL_TAP_DIR -and $lane) {
            $tpp = Get-AirebFreePort
            Start-Process -WindowStyle Hidden -FilePath 'node' -ArgumentList 'F:\backup\AI\aireb-tools\ol-sse-tap.cjs', "$tpp", "$gp", $env:OL_TAP_DIR
            for ($i = 0; $i -lt 20 -and -not (Test-AirebPortUp $tpp); $i++) { Start-Sleep -Milliseconds 150 }
            if (Test-AirebPortUp $tpp) { $lane = 'http://127.0.0.1:' + $tpp }
        }
    } catch { }
    # Session registry: nothing local stays running by default. Each ol session leaves a PID
    # file; when the last one exits and no other client is connected, the model is unloaded
    # and Ollama + llama-server + ol-shim are stopped (zero VRAM/RAM until the next ol).
    # FIXED path, never $env:TEMP: terminals and Claude-launched shells have different TEMP
    # (AppData\Local\Temp vs C:\Temp) -> two registries -> one ol's exit killed the other's live stack.
    $reg = 'F:\backup\AI\aireb-tools\ol-sessions'; [void][IO.Directory]::CreateDirectory($reg)
    Write-OolTrace 'ol: shim/guard ready'
    $mine = Join-Path $reg ([string]$PID); Set-Content -LiteralPath $mine -Value $m
    # Reaper (hidden, single instance): stops the stack once no ol session and no client is left, even when this exit saw a lingering client.
    try { Start-Process -WindowStyle Hidden -FilePath powershell.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'F:\backup\AI\aireb-tools\ol-reaper.ps1', '-Port', [string](Get-AirebOllamaPort) } catch { }
    $script:AIREB_DIRECT = $true
    Write-OolTrace 'ol: reaper started'
    # ECONNREFUSED guard: the front guard can be gone (idle exit / crash) -> re-raise it right before Claude starts, so the session never hits a dead port.
    if ($gp -and $tp -and -not (Test-AirebPortUp $gp)) {
        Start-Process -WindowStyle Hidden -FilePath 'node' -ArgumentList 'F:\backup\AI\aireb-tools\ol-shim-guard.cjs', "$gp", "$tp"
        for ($i = 0; $i -lt 60 -and -not (Test-AirebPortUp $gp); $i++) { Start-Sleep -Milliseconds 150 }
    }
    try { Write-OolTrace ('model ready: ' + $m); Invoke-AirebClaudeLane $lane $m 'nokey' @args }
    finally {
        $script:AIREB_DIRECT = $false
        Remove-Item -LiteralPath $mine -ErrorAction SilentlyContinue
        # SPEED (2026-12-04, user order 'answer ... in less than 30 seconds'): a cold llama-server load costs ~40 s per call.
        # Keep the stack WARM for OL_WARM_MIN idle minutes (default 15; 0 = stop at exit as before); ol-reaper stops it after that window.
        $wm = 15; if ($env:OL_WARM_MIN -match '^\d+$') { $wm = [int]$env:OL_WARM_MIN }
        if ($wm -gt 0) { Set-Content -LiteralPath 'F:\backup\AI\aireb-tools\ol-warm-until.txt' -Value ((Get-Date).AddMinutes($wm).ToString('o')) } else { Stop-AirebIdleLocal $u }
    }
}

function Stop-AirebIdleLocal {
    # Stops the local stack only when no ol session is alive and nobody else is connected.
    $u = if ($args.Count -gt 0 -and $args[0]) { [string]$args[0] } else { 'http://127.0.0.1:' + (Get-AirebOllamaPort) }
    $reg = 'F:\backup\AI\aireb-tools\ol-sessions'
    foreach ($f in @(Get-ChildItem -LiteralPath $reg -File -ErrorAction SilentlyContinue)) {
        if (-not (Get-Process -Id ([int]$f.Name) -ErrorAction Ignore)) { Remove-Item -LiteralPath $f.FullName -ErrorAction Ignore }
    }
    if (@(Get-ChildItem -LiteralPath $reg -File -ErrorAction SilentlyContinue).Count -gt 0) { return 'busy: ol session alive' }
    $port = Get-AirebOllamaPort; try { $port = ([Uri]$u).Port } catch { }
    $shim = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'ol-shim' })
    $shimPids = @($shim | ForEach-Object { [int]$_.ProcessId })
    $others = @(Get-NetTCPConnection -LocalPort $port -State Established -ErrorAction Ignore | Where-Object { $shimPids -notcontains [int]$_.OwningProcess -and $_.OwningProcess -ne 0 })
    $clients = @(Get-NetTCPConnection -RemotePort $port -State Established -ErrorAction Ignore | Where-Object { $shimPids -notcontains [int]$_.OwningProcess -and [int]$_.OwningProcess -ne $PID })   # own keep-alive pool (Invoke-RestMethod) is not a client
    if ($clients.Count -gt 0) { return 'busy: another client is using Ollama' }
    $shimClients = @(Get-NetTCPConnection -RemotePort 21435 -State Established -ErrorAction Ignore | Where-Object { [int]$_.OwningProcess -ne $PID -and [int]$_.OwningProcess -ne 0 })
    if ($shimClients.Count -gt 0) { return 'busy: a client is connected to ol-shim' }
    if (@(Get-ChildItem -LiteralPath (Join-Path $env:LOCALAPPDATA 'Temp\ol-sessions'), 'C:\Temp\ol-sessions' -File -ErrorAction Ignore | Where-Object { Get-Process -Id ([int]$_.Name) -ErrorAction Ignore }).Count -gt 0) { return 'busy: ol session alive (legacy registry)' }
    try {
        $ps = Invoke-RestMethod -Uri ($u + '/api/ps') -TimeoutSec 3
        foreach ($mm in @($ps.models)) { $null = Invoke-RestMethod -Method Post -Uri ($u + '/api/generate') -ContentType 'application/json' -Body (@{ model = $mm.name; keep_alive = 0 } | ConvertTo-Json) -TimeoutSec 30 }
    } catch { }
    $shim | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction Ignore }
    Get-Process ollama, llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    return 'stopped: no local model process left running'
}

function olc {
    $m = $script:AIREB_DEFAULT_MODEL
    $rest = @()
    if ($args.Count -gt 0 -and $args[0] -is [string] -and $args[0] -notmatch '^-') {
        $m = $args[0]
        if ($args.Count -gt 1) { $rest = $args[1..($args.Count-1)] }
    } elseif ($args.Count -gt 0) { $rest = $args }
    Invoke-AirebClaudeLane $script:AIREB_OLLAMA_URL $m 'nokey' @rest
}

function ol1 { Ensure-LiteLLMProxy | Out-Null; Invoke-AirebClaudeLane $script:AIREB_BRIDGE_URL 'claude-sonnet-5-5' 'key' @args }
function olmimo { Ensure-LiteLLMProxy | Out-Null; Invoke-AirebClaudeLane $script:AIREB_BRIDGE_URL 'mimo' 'key' @args }   # legacy ol2 (bridge mimo pool), kept under a new name
# ol2 (2026-12-04): the DIRECT local lane like `ol`, but on the best NON-uncensored model for this box (RTX 5080 16GB):
# gpt-oss:20b (OpenAI open model, MXFP4 ~13GB, fits VRAM fully -> ~177-182 tok/s measured, strong native tool calling).
# Runs through `ol` with: OL_MODEL=gpt-oss:20b, OL_LLAMA_JSON=ol2-llama.json (harmony chat template, no draft-mtp/mmproj,
# auto-fit layers), preferred ports engine 21459 / guard 21455 (auto-switched to free ports if taken), and LEAN tools.
# LEAN is REQUIRED: the full DIRECT lane sends ~119 deferred tools (user skills/plugins/MCP); the 20B model drowns in them and
# replies "Acknowledged."/"0" without calling a tool (verified 2026-12-04: isolated claude -p with core tools PASSED, with the
# 119-tool set FAILED). Lean = Bash/Read/Write/Edit/Glob/Grep/TodoWrite + olweb web search. One GPU = one model: starting ol2
# stops a running ol engine (and vice versa). Every OL_* variable it touches is restored afterwards.
# ool4: ol lane pinned to Qwen4-35B-A3B uncensored (Ollama blob) on llama.cpp; OL_LLAMA_JSON = ool4-llama.json. Falls back to gpt-oss (ol2) if this model cannot load. Same env restore as ol2.
# 2026-12-07 SPEED FLOOR 60 tok/s: ool4 probes the running engine (48 tokens, idle slot only); below 60 it stops the engine and
# escalates to the next lighter tier (ool4-llama-t1..t4.json, less VRAM = no spill). Tier kept in ool4-tier.txt. Live tok/s is in the status bar (ol-statusline.mjs).
# 2026-12-07 ralp guard v2: the old guard measured nothing on a fresh launch (no engine = no probe) and its t2..t4 put MORE
# experts on the CPU (slower). Measured cause of slow runs: CPU contention (8 logical CPUs, ~80% busy without llama) makes
# -t 8 decode straggle (t1 -t 8: 66 then 24 tok/s; -t 6 -prio 2: 61-65). v2: on EVERY ool launch the guard starts (or reuses)
# the engine with the saved tier, decodes 2 x 128 tokens, and below 60 tok/s restarts on the next tier (wraps around) until
# one measures >= 60; that engine is then reused by `ol` (same model = no restart). OOL4_GUARD=0 skips the guard.
function Write-OolTick([string]$Label, [int]$Sec) { if ($env:OOL_QUIET -ne '1') { Write-Host -NoNewline ("`r ool: {0}... {1} s   " -f $Label, $Sec) -ForegroundColor Yellow } }   # ralp: one live elapsed line while a wait runs (updated in place every second)
function Invoke-OolTicked([string]$Label, [scriptblock]$Block, [object[]]$ArgList) {
    $j = Start-Job -ScriptBlock $Block -ArgumentList $ArgList
    for ($i = 0; $i -lt 480 -and $j.State -eq 'Running'; $i++) { Start-Sleep -Milliseconds 500; if ($i % 2) { Write-OolTick $Label ([int](($i + 1) / 2)) } }
    Write-Host ''
    try { Receive-Job -Job $j -Wait -ErrorAction SilentlyContinue } finally { Remove-Job -Job $j -Force -ErrorAction SilentlyContinue }
}
$script:OolHbSrc = 'using System; using System.Runtime.InteropServices; using System.Threading; public static class OolHeartbeat { static volatile bool _stop; [DllImport("kernel32.dll")] static extern IntPtr GetStdHandle(int n); [DllImport("kernel32.dll")] static extern bool GetConsoleMode(IntPtr h, out uint m); public static void StartTui(string label, DateTime t0, int maxSec) { _stop = false; var t = new Thread(() => { DateTime b = DateTime.Now; IntPtr h = GetStdHandle(-10); int tick = 0; bool up = false; while (!_stop && (DateTime.Now - b).TotalSeconds < maxSec) { uint m; if ((DateTime.Now - b).TotalMilliseconds > 500 && GetConsoleMode(h, out m) && (m & 2) == 0) { up = true; break; } if (tick % 5 == 0) Console.Error.Write(string.Format("\r ool {0} {1,6:N1}s  {2} ({3:N1}s)   ", DateTime.Now.ToString("HH:mm:ss"), (DateTime.Now - t0).TotalSeconds, label, (DateTime.Now - b).TotalSeconds)); tick++; Thread.Sleep(50); } if (up) Console.Error.Write(string.Format("\r ool {0} {1,6:N1}s  TUI up (claude took the screen) after {2:N1}s of loading   \r\n", DateTime.Now.ToString("HH:mm:ss"), (DateTime.Now - t0).TotalSeconds, (DateTime.Now - b).TotalSeconds)); }); t.IsBackground = true; t.Start(); } public static void Start(string label, int everySec, DateTime t0) { _stop = false; var t = new Thread(() => { while (!_stop) { Console.Error.WriteLine(string.Format("ool {0} {1,6:N1}s  {2}", DateTime.Now.ToString("HH:mm:ss"), (DateTime.Now - t0).TotalSeconds, label)); for (int i = 0; i < everySec * 10 && !_stop; i++) Thread.Sleep(100); } }); t.IsBackground = true; t.Start(); } public static void Stop() { _stop = true; } }'
function Start-OolHeartbeat([string]$Label) {
    if ($env:OOL_QUIET -eq '1') { return }
    try { if (-not ('OolHeartbeat' -as [type])) { Add-Type -TypeDefinition $script:OolHbSrc -ErrorAction Stop }; $t0 = if ($env:OOL_T0) { [datetime]$env:OOL_T0 } else { Get-Date }; [OolHeartbeat]::Start($Label, 4, $t0) } catch { }
}
function Start-OolTuiTicker([string]$Label) {
    if ($env:OOL_QUIET -eq '1' -or [Console]::IsInputRedirected -or [Console]::IsOutputRedirected) { return }
    try { if (-not ('OolHeartbeat' -as [type])) { Add-Type -TypeDefinition $script:OolHbSrc -ErrorAction Stop }; $t0 = if ($env:OOL_T0) { [datetime]$env:OOL_T0 } else { Get-Date }; [OolHeartbeat]::StartTui($Label, $t0, 45) } catch { }
}
function Stop-OolHeartbeat { try { if ('OolHeartbeat' -as [type]) { [OolHeartbeat]::Stop() } } catch { } }
function Write-OolTrace([string]$Label) { if ($env:OOL_QUIET -ne '1') { $sec = if ($env:OOL_T0) { ((Get-Date) - [datetime]$env:OOL_T0).TotalSeconds } else { if (-not $script:OolT0) { $script:OolT0 = [Diagnostics.Stopwatch]::StartNew() }; $script:OolT0.Elapsed.TotalSeconds }; [Console]::Error.WriteLine(('ool {0} {1,6:N1}s  {2}' -f (Get-Date -Format 'HH:mm:ss'), $sec, $Label)) } }   # ralp 2026-12-09: progress is ALWAYS on (was OOL_TRACE=1 only); OOL_QUIET=1 silences it
function Get-Ool4Tps {
    param([int]$Port = 21449, [int]$Tokens = 128)
    try {
        $sl = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/slots" -TimeoutSec 3
        if (@($sl | Where-Object { $_.is_processing }).Count) { return -1 }
        $b = @{ prompt = 'Write a long detailed essay about the history of rivers.'; n_predict = $Tokens; temperature = 0.7; cache_prompt = $false; ignore_eos = $true } | ConvertTo-Json
        $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/completion" -Method Post -ContentType 'application/json' -Body $b -TimeoutSec 90
        return [double]$r.timings.predicted_per_second
    } catch { return -1 }
}
function Get-Ool4Blob {
    param([string]$Model)
    $store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if (-not $store) { $store = 'F:\backup\windowsapps\installed\ollama\models' }
    return (Get-AirebModelBlob $Model $store)
}
function Get-AirebModelBlob {
    # Ollama model tag -> its GGUF blob path, or $null when the manifest/blob is missing (never a half path).
    # Looks in manifests\ AND manifests-v2\ (newer Ollama builds write the v2 tree).
    param([string]$Model, [string]$Store)
    if (-not $Store) { $Store = [Environment]::GetEnvironmentVariable('OLLAMA_MODELS', 'User'); if (-not $Store) { $Store = 'F:\backup\windowsapps\installed\ollama\models' } }
    $nm = $Model; if ($nm -notmatch ':') { $nm += ':latest' }
    $parts = $nm -split ':', 2; $repo = $parts[0]; if ($repo -notmatch '/') { $repo = 'library/' + $repo }; if ($repo -notmatch '^[^/]+\.[^/]+/') { $repo = 'registry.ollama.ai/' + $repo }
    foreach ($md in 'manifests', 'manifests-v2') {
        $mf = Join-Path $Store ($md + '\' + ($repo -replace '/', '\') + '\' + $parts[1])
        if (-not (Test-Path -LiteralPath $mf)) { continue }
        try {
            $layer = @((Get-Content -LiteralPath $mf -Raw -ErrorAction Stop | ConvertFrom-Json).layers | Where-Object { $_.mediaType -eq 'application/vnd.ollama.image.model' })[0]
            if (-not $layer.digest) { continue }
            $b = Join-Path $Store ('blobs\' + (([string]$layer.digest) -replace ':', '-'))
            if (Test-Path -LiteralPath $b -PathType Leaf) { return $b }
        } catch { }
    }
    return $null
}
function Stop-Ool4Engine {
    Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match 'ol-shim' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    $e = @(Get-Process llama-server -ErrorAction SilentlyContinue); $e | Stop-Process -Force -ErrorAction SilentlyContinue
    # ralp s#2: wait until VRAM stops falling (a game can hold GBs, so 'below 3000 MB' may never come); max ~6 s
    if ($e.Count) { for ($wt = 0; $wt -lt 40 -and @($e | Where-Object { -not $_.HasExited }).Count; $wt++) { Start-Sleep -Milliseconds 500; if ($wt % 2) { Write-OolTick 'stopping engine' ([int](($wt + 1) / 2)) } }; $last = 999999; for ($i = 0; $i -lt 12; $i++) { $vu = 0; try { $vu = [int]((& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1)) } catch { }; if ($vu -lt 3000 -or ($last - $vu) -lt 200) { break }; $last = $vu; Start-Sleep -Milliseconds 500; if ($i % 2) { Write-OolTick 'waiting for GPU memory' ([int](($i + 1) / 2)) } }; Write-Host '' }
    Write-OolTrace 'engine stopped'
}
function Start-Ool4Engine {
    param([string]$Json, [string]$Model)
    $lc = Get-Content -LiteralPath $Json -Raw | ConvertFrom-Json; $lp = [int]$lc.port
    # ralp 2317 box5 (PC safety): the engine loads ~20 GB into RAM (--load-mode none); refuse to start when free commit is short, so the PC never pages/freezes
    $os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue; $fc = if ($os) { [double]$os.FreeVirtualMemory / 1MB } else { 999 }
    $minGB = 24; if ($env:OOL_MIN_FREE_GB) { $minGB = [double]$env:OOL_MIN_FREE_GB }
    if ($fc -lt $minGB) { Write-Host ("ool: only {0:N1} GB free memory (needs {1} GB) - engine NOT started to protect the PC; close some apps and retry" -f $fc, $minGB) -ForegroundColor Red; Write-OolTrace "engine refused: free commit $fc GB"; return $null }
    $la = @('--model', (Get-Ool4Blob $Model), '--alias', $Model, '--port', [string]$lp) + @($lc.args); Write-OolTrace 'engine process starting'
    $p = Start-Process -PassThru -WindowStyle Hidden -FilePath $lc.exe -ArgumentList (($la | ForEach-Object { if ("$_" -match '\s') { '"' + $_ + '"' } else { "$_" } }) -join ' ') -RedirectStandardError 'F:\backup\AI\aireb-tools\llama-server-ol.log' -RedirectStandardOutput 'F:\backup\AI\aireb-tools\llama-server-ol.out'; Write-OolTrace "engine pid $($p.Id) spawned"
    # ralp 2317 box5 (PC safety): llama --prio raises the whole process to High class (seen: High + CPU 100%) = desktop can freeze; pin it to Normal once it has set its own class
    if ($p) { $pp = $p; $null = Start-Job -ScriptBlock { param($id) for ($i = 0; $i -lt 30; $i++) { Start-Sleep -Milliseconds 500; try { $x = Get-Process -Id $id -ErrorAction Stop; if ($x.PriorityClass -ne 'Normal') { $x.PriorityClass = 'Normal' } } catch { return } } } -ArgumentList $pp.Id }
    if (-not $p) { return $false }
    $sw = [Diagnostics.Stopwatch]::StartNew(); $ls = -1; while ($sw.Elapsed.TotalSeconds -lt 180 -and -not $p.HasExited) { if (Test-AirebPortUp $lp) { try { if ((Invoke-RestMethod "http://127.0.0.1:$lp/health" -TimeoutSec 2).status -eq 'ok') { Write-Host ''; return $true } } catch { } }; Start-Sleep -Milliseconds 200; $s = [int]$sw.Elapsed.TotalSeconds; if ($s -ne $ls) { $ls = $s; Write-OolTick 'loading model into GPU' $s } }; Write-Host ''
    return $false
}
function Get-Ool4DwmVram {
    # MB of dedicated VRAM held by dwm.exe (it leaks to 5+ GB and starves llama of VRAM)
    $d = Get-Process dwm -ErrorAction SilentlyContinue | Select-Object -First 1; if (-not $d) { return 0 }
    $g = (Get-Counter '\GPU Process Memory(*)\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples
    return [int](($g | Where-Object { $_.InstanceName -match "pid_$($d.Id)_" } | Measure-Object CookedValue -Sum).Sum / 1MB)
}
function Invoke-Ool4VramReclaim {
    # speed guard step 0: dwm over 1500 MB VRAM = restart it (silent elevation), at most once per 3 minutes
    param([switch]$Force)
    # ralp 2317 box5 (PC safety): restarting dwm.exe (the desktop compositor) blanks/flickers the screen and can hang apps - never done any more; set OOL_ALLOW_DWM_RESTART=1 to re-enable
    if ($env:OOL_ALLOW_DWM_RESTART -ne '1') { return $false }
    $T = 'F:\backup\AI\aireb-tools'; $st = "$T\ool4-dwm-reclaim.stamp"
    $dv = Get-Ool4DwmVram; if (-not $Force -and $dv -lt 1200) { return $false }
    if ((Test-Path -LiteralPath $st) -and ((Get-Date) - (Get-Item -LiteralPath $st).LastWriteTime).TotalMinutes -lt 3) { return $false }
    Set-Content -LiteralPath $st -Value (Get-Date -Format s)
    Write-Host ("ool: speed guard - dwm holds {0} MB VRAM, restarting dwm to free it for the engine" -f $dv) -ForegroundColor DarkGray
    try { $p = Start-Process powershell.exe -Verb RunAs -WindowStyle Hidden -PassThru -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "$T\ool4-dwm-reclaim.ps1"; [void]$p.WaitForExit(10000) } catch { return $false }
    Start-Sleep -Seconds 3; return $true
}
function Select-Ool4Tier {
    # floor 66 on the short empty-context probe: real ool generation runs ~10% below the probe (box5test2: probe 64 -> real 58),
    # so the probe must clear 66 for real work to stay >= 60. Tier 4 (-t 8) measured 7-19 tok/s: dropped from the ladder.
    $T = 'F:\backup\AI\aireb-tools'; $tf = "$T\ool4-tier.txt"; $max = 3; $floor = 66
    $model = 'hf.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF:Q4_K_M'
    $tier = 1; try { $tier = [int](Get-Content -LiteralPath $tf -ErrorAction Stop | Select-Object -First 1) } catch { }
    if ($tier -lt 1 -or $tier -gt $max) { $tier = 1 }
    if ($env:OOL4_GUARD -eq '0') { return "$T\ool4-llama-t$tier.json" }
    # 2026-12-07 FAST PATH (ool must begin within 10 s): the engine on the saved tier already serves this model with this tier's args and was
    # proven >= floor in the last 10 minutes (the watchdog keeps it fast while ool runs) -> no dwm restart, no 3 probe generations, return now.
    try {
        $cf = "$T\ool4-lastok.json"; $jf = "$T\ool4-llama-t$tier.json"
        if (Test-Path -LiteralPath $cf) {
            $ok = Get-Content -LiteralPath $cf -Raw | ConvertFrom-Json
            if ([int]$ok.tier -eq $tier -and ((Get-Date) - [datetime]$ok.time).TotalSeconds -lt 3600 -and [double]$ok.tps -ge $floor) {
                $lc0 = Get-Content -LiteralPath $jf -Raw | ConvertFrom-Json; $lp0 = [int]$lc0.port
                $cl0 = (Get-CimInstance Win32_Process -Filter "Name='llama-server.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match "--port $lp0( |$)" } | Select-Object -First 1).CommandLine
                if ($cl0 -and $cl0.Contains($model) -and $cl0.Contains((@($lc0.args) -join ' '))) {
                    # ralp s2b: proven <1 h ago + same engine/args. An idle engine gets ONE 48-token probe (~1 s) so a slowed engine (dwm leak, CPU hog) still falls to the full ladder; a busy one (another ool session) is kept as is.
                    $q0 = if (((Get-Date) - [datetime]$ok.time).TotalSeconds -lt 600) { -1 } else { Get-Ool4Tps -Port $lp0 -Tokens 48 }   # proven <10 min ago: no probe at all
                    if ($q0 -lt 0 -or $q0 -ge $floor) {
                        if ($q0 -ge $floor) { try { @{ tier = $tier; tps = $q0; time = (Get-Date).ToString('o') } | ConvertTo-Json | Set-Content -LiteralPath $cf } catch { } }
                        Write-Host ("ool: engine tier {0} proven {1:N1} tok/s - start now" -f $tier, $(if ($q0 -ge $floor) { $q0 } else { [double]$ok.tps })) -ForegroundColor DarkGray
                        return $jf
                    }
                }
            }
        }
    } catch { }
    # ralp s3 box 6 (user: ool must answer ~10 s after sending): the probe ladder below restarts the 20 GB engine per tier (~40 s each,
    # measured 81 s to answer 'ok'). Default now: reuse ANY loaded tier engine at once; cold = free dwm VRAM, start the saved tier, no probes.
    # The in-run watchdog keeps the speed up while ool runs. OOL4_LADDER=1 = the old full probe ladder.
    if ($env:OOL4_LADDER -ne '1') {
        $run = @(Get-CimInstance Win32_Process -Filter "Name='llama-server.exe'" -ErrorAction SilentlyContinue | ForEach-Object { $_.CommandLine })
        # ralp s#2: loop variable is $tn - '$t' IS '$T' in PowerShell (case-insensitive) and clobbered the tools folder -> null exe, 15 min hang
        foreach ($tn in @(@($tier) + @(1..$max | Where-Object { $_ -ne $tier }))) {
            $jt = "$T\ool4-llama-t$tn.json"; try { $lct = Get-Content -LiteralPath $jt -Raw -ErrorAction Stop | ConvertFrom-Json } catch { continue }
            $hit = $run | Where-Object { $_ -and $_ -match "--port $([int]$lct.port)( |$)" -and $_.Contains($model) -and $_.Contains((@($lct.args) -join ' ')) } | Select-Object -First 1
            if ($hit) { Set-Content -LiteralPath $tf -Value $tn; Write-Host ("ool: engine tier {0} already loaded - start now" -f $tn) -ForegroundColor DarkGray; return $jt }
        }
        if (Invoke-Ool4VramReclaim) { $tier = 1 }
        $jt = "$T\ool4-llama-t$tier.json"; Write-Host ("ool: starting engine tier {0}..." -f $tier) -ForegroundColor DarkGray
        Stop-Ool4Engine; if (Start-Ool4Engine $jt $model) { Set-Content -LiteralPath $tf -Value $tier; return $jt }
        Write-Host "ool: tier $tier engine did not start - trying the ladder" -ForegroundColor Yellow
    }
    # free leaked dwm VRAM first; a freshly freed card runs tier 1 (fastest), so start the ladder there
    if (Invoke-Ool4VramReclaim) { $tier = 1; Stop-Ool4Engine }
    $best = $tier; $bestTps = -1; $reclaimed = $false
    for ($n = 0; $n -lt $max; $n++) {
        $j = "$T\ool4-llama-t$tier.json"; $lc = Get-Content -LiteralPath $j -Raw | ConvertFrom-Json; $lp = [int]$lc.port
        # reuse a running engine only if it serves this model with exactly this tier's args
        $cl = (Get-CimInstance Win32_Process -Filter "Name='llama-server.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match "--port $lp( |$)" } | Select-Object -First 1).CommandLine
        $same = $cl -and $cl.Contains($model) -and $cl.Contains((@($lc.args) -join ' '))
        if (-not $same) {
            Write-Host ("ool: speed guard - starting engine tier {0} ({1})..." -f $tier, (Split-Path $j -Leaf)) -ForegroundColor DarkGray
            Stop-Ool4Engine
            if (-not (Start-Ool4Engine $j $model)) { Write-Host "ool: tier $tier engine did not start" -ForegroundColor Yellow; $tier = $tier % $max + 1; continue }
        }
        $a = Get-Ool4Tps -Port $lp; if ($a -lt 0) { Write-Host "ool: engine busy - keeping tier $tier" -ForegroundColor DarkGray; Set-Content -LiteralPath $tf -Value $tier; return $j }
        # first generation on a fresh engine is a fast outlier: judge by the slower of gens 2 and 3
        $b = Get-Ool4Tps -Port $lp; $c = Get-Ool4Tps -Port $lp
        $tps = @(@($b, $c) | Where-Object { $_ -ge 0 }); $tps = if ($tps.Count) { ($tps | Measure-Object -Minimum).Minimum } else { $a }
        if ($tps -lt $floor -and -not $reclaimed -and (Get-Ool4DwmVram) -ge 800) {
            $reclaimed = $true
            if (Invoke-Ool4VramReclaim -Force) { Write-Host ("ool: engine {0:N1} tok/s (< {1}) - freed dwm VRAM, restarting tier {2}" -f $tps, $floor, $tier) -ForegroundColor Yellow; Stop-Ool4Engine; Start-Sleep -Seconds 8; $n--; continue }
        }
        # a reading far below the floor right after a dwm restart / engine start is a settle artefact: settle and re-probe this tier once
        if ($tps -ge 0 -and $tps -lt 40) { Start-Sleep -Seconds 8; $null = Get-Ool4Tps -Port $lp; $r2 = Get-Ool4Tps -Port $lp; if ($r2 -gt $tps) { $tps = $r2 } }
        if ($tps -gt $bestTps) { $bestTps = $tps; $best = $tier }
        if ($tps -ge $floor) {
            try { @{ tier = $tier; tps = $tps; time = (Get-Date).ToString('o') } | ConvertTo-Json | Set-Content -LiteralPath "$T\ool4-lastok.json" } catch { }
            Set-Content -LiteralPath $tf -Value $tier
            Write-Host ("ool: engine {0:N1} tok/s (>= {1}, tier {2})" -f $tps, $floor, $tier) -ForegroundColor DarkGray
            return $j
        }
        Write-Host ("ool: engine measured {0:N1} tok/s (< {1}) on tier {2} - restarting on tier {3}" -f $tps, $floor, $tier, ($tier % $max + 1)) -ForegroundColor Yellow
        $tier = $tier % $max + 1
    }
    # no tier reached the floor this time: use the fastest one measured (ol restarts it if needed)
    Set-Content -LiteralPath $tf -Value $best
    Write-Host ("ool: no tier reached {0} tok/s now (best {1:N1} on tier {2}) - using tier {2}" -f $floor, $bestTps, $best) -ForegroundColor Yellow
    return "$T\ool4-llama-t$best.json"
}
function Select-Ool4TierOld {
    $T = 'F:\backup\AI\aireb-tools'; $tf = "$T\ool4-tier.txt"
    $tier = 1; try { $tier = [int](Get-Content -LiteralPath $tf -ErrorAction Stop | Select-Object -First 1) } catch { }
    if ($tier -lt 1 -or $tier -gt 4) { $tier = 1 }
    $tps = Get-Ool4Tps
    if ($tps -ge 0 -and $tps -lt 60 -and $tier -lt 4) {
        $tier++; Set-Content -LiteralPath $tf -Value $tier
        Write-Host ("ool: engine measured {0:N1} tok/s (< 60) - restarting on lighter tier {1}" -f $tps, $tier) -ForegroundColor Yellow
        Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
        Get-Process llama-server -ErrorAction SilentlyContinue | Wait-Process -Timeout 20 -ErrorAction SilentlyContinue
    } elseif ($tps -ge 60) { Write-Host ("ool: engine {0:N1} tok/s (ok, tier {1})" -f $tps, $tier) -ForegroundColor DarkGray }
    return "$T\ool4-llama-t$tier.json"
}
function Test-Ool4Kit {
    # 2026-12-14 SELF-HEAL: F:\backup once lost the whole kit (tools dir, tier files, engine, model) and ool spewed 40 red errors.
    # Missing piece -> ool-repair.ps1 (F: copy, else the C:\Users\Admin\.local\bin copy) restores it; still missing -> $false.
    $T = 'F:\backup\AI\aireb-tools'
    $kit = @('F:\backup\AI\AI-Rebuild\aireb-lanes.ps1', "$T\ool4-llama-t1.json", "$T\ool4-llama-t2.json", "$T\ool4-llama-t3.json", "$T\ol-shim.cjs", "$T\ol-shim-guard.cjs", "$T\ol-mcp.json", "$T\ool4-watchdog.ps1", 'F:\backup\AI\llama-b13036-cuda13.5\llama-server.exe')
    $miss = @($kit | Where-Object { -not (Test-Path -LiteralPath $_) })
    $blob = $null; try { $blob = Get-Ool4Blob 'hf.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF:Q4_K_M' } catch { }
    if (-not $blob -or -not (Test-Path -LiteralPath $blob)) { $miss += 'model blob' }
    if (-not $miss.Count) { return $true }
    Write-Host ('ool: kit incomplete (' + (($miss | ForEach-Object { Split-Path $_ -Leaf }) -join ', ') + ') - self-repair...') -ForegroundColor Yellow
    $rp = "$T\ool-repair.ps1"; if (-not (Test-Path -LiteralPath $rp)) { $rp = Join-Path $env:USERPROFILE '.local\bin\ool-repair.ps1' }
    if (-not (Test-Path -LiteralPath $rp)) { $rp = 'C:\Users\Admin\.local\bin\ool-repair.ps1' }
    if (Test-Path -LiteralPath $rp) { & powershell -NoProfile -ExecutionPolicy Bypass -File $rp | Out-Host; return ($LASTEXITCODE -eq 0) }
    Write-Host 'ool: ool-repair.ps1 not found anywhere - cannot self-repair' -ForegroundColor Red; return $false
}
function ool4 {
    if (-not (Test-Ool4Kit)) { Write-Host 'ool: kit is incomplete - not starting (see the lines above)' -ForegroundColor Red; $global:LASTEXITCODE = 1; return 1 }
    $keys = 'OL_MODEL', 'OL_LLAMA_JSON', 'OL_ENGINE', 'OL_LEAN', 'OL_GUARD_PORT', 'OL_LLAMA_CFG', 'OL_SHIM_INNER', 'OL_NO_FALLBACK', 'OL_WARM_MIN'
    $prev = @{}; foreach ($k in $keys) { $prev[$k] = [Environment]::GetEnvironmentVariable($k, 'Process') }
    # ralp s2b (user: ool must begin ~10 s after sending): keep the engine WARM 120 min after ool exits (a cold 20 GB model load takes ~40 s); OOL4_WARM_MIN=<min> overrides, 0 = stop at exit
    if ($env:OOL4_WARM_MIN -match '^\d+$') { $env:OL_WARM_MIN = $env:OOL4_WARM_MIN } elseif (-not $env:OL_WARM_MIN) { $env:OL_WARM_MIN = '120' }   # user 15:27: keep WARM 120 min after exit (cold 20 GB load = 33-40 s)
    # in-run watchdog (started before the guard so its probes already run without CPU hogs): demotes CPU hogs,
    # keeps llama High, frees dwm's leaked VRAM - keeps the engine >= 60 tok/s while this ool session runs
    $wd = $null; if ($env:OOL4_GUARD -ne '0') { try { $wd = Start-Process powershell.exe -WindowStyle Hidden -PassThru -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', 'F:\backup\AI\aireb-tools\ool4-watchdog.ps1', '-ParentPid', $PID; Start-Sleep -Milliseconds 300 } catch { } }
    Write-OolTrace 'engine check: watchdog started'
    $tierJson = Select-Ool4Tier
    Write-OolTrace 'engine check: tier selected'
    $env:OL_MODEL = 'hf.co/OpenUncensored/Qwen4-35B-A3B-Uncensored-GGUF:Q4_K_M'; $env:OL_LLAMA_JSON = $tierJson; $env:OL_ENGINE = 'llama'; $env:OL_NO_FALLBACK = '1'
    $env:OL_LEAN = '0'; if ($env:OOL4_LEAN -eq '1') { $env:OL_LEAN = '1' }; $env:OL_GUARD_PORT = '21465'
    try { Write-OolTrace 'engine check: ol lane'; ol @args }
    finally { if ($wd) { Set-Content -LiteralPath 'F:\backup\AI\aireb-tools\ool4-watchdog.stop' -Value 1; Write-OolTrace 'closing watchdog'; for ($wi = 0; $wi -lt 12 -and -not $wd.HasExited; $wi++) { Start-Sleep -Milliseconds 500; if ($wi % 2) { Write-OolTick 'closing watchdog' ([int](($wi + 1) / 2)) } }; Write-Host ''; if (-not $wd.HasExited) { Stop-Process -Id $wd.Id -Force -ErrorAction SilentlyContinue } }; foreach ($k in $keys) { [Environment]::SetEnvironmentVariable($k, $prev[$k], 'Process') } }
}

function ool { ool4 @args }
function ool-q4 { ool4 @args }   # box 2 alias: same Qwen4 lane as ool/ool4

function ol2 {
    $keys = 'OL_MODEL', 'OL_LLAMA_JSON', 'OL_ENGINE', 'OL_LEAN', 'OL_GUARD_PORT', 'OL_LLAMA_CFG', 'OL_SHIM_INNER'
    $prev = @{}; foreach ($k in $keys) { $prev[$k] = [Environment]::GetEnvironmentVariable($k, 'Process') }
    $env:OL_MODEL = 'gpt-oss:20b'; $env:OL_LLAMA_JSON = 'F:\backup\AI\aireb-tools\ol2-llama.json'; $env:OL_ENGINE = 'llama'
    # 2026-12-04: FULL PARITY by default (same tools, MCP, skills, / commands, plugins, agents as normal claude); OL2_LEAN=1 = old core-tools-only lane.
    $env:OL_LEAN = '0'; if ($env:OL2_LEAN -eq '1') { $env:OL_LEAN = '1' }; $env:OL_GUARD_PORT = '21455'
    try { ol @args }
    finally { foreach ($k in $keys) { [Environment]::SetEnvironmentVariable($k, $prev[$k], 'Process') } }
}
function ol3 { Ensure-LiteLLMProxy | Out-Null; Invoke-AirebClaudeLane $script:AIREB_BRIDGE_URL 'claude-opus-5-5' 'key' @args }
function ol4 { Ensure-LiteLLMProxy | Out-Null; Invoke-AirebClaudeLane $script:AIREB_BRIDGE_URL 'claude-haiku-5-5' 'key' @args }
function olg { Ensure-LiteLLMProxy | Out-Null; Invoke-AirebClaudeLane $script:AIREB_BRIDGE_URL 'claude-fable-5-2' 'key' @args }
function ol5 { Ensure-NimShim | Out-Null; Invoke-AirebClaudeLane $script:AIREB_NIM_URL 'nvidia/nemotron-3-ultra-550b-a55b' 'key' @args }
function ol6 { Ensure-NimShim | Out-Null; Invoke-AirebClaudeLane $script:AIREB_NIM_URL 'nvidia/nemotron-3.5-lightning-30b-a3b' 'key' @args }   # s8: nvidia/gpt-oss-20b was retired by NIM (HTTP 410 in tach-errors.log; lane only passed via local fallback)
function oln { Ensure-NimShim | Out-Null; Invoke-AirebClaudeLane $script:AIREB_NIM_URL 'nvidia/nemotron-3.5-lightning-30b-a3b' 'key' @args }

function ols {
    $s = Join-Path $script:AIREB_ROOT 'stop-aireb.ps1'
    if (Test-Path -LiteralPath $s) { & $s @args }
    else { Write-Host ('AI-Rebuild: stop-aireb.ps1 missing at ' + $s) -ForegroundColor Red }
}

function oll {
    Write-Host ''
    Write-Host ' AI-Rebuild lanes' -ForegroundColor Cyan
    Write-Host ' ----------------------------------------------------------------'
    Write-Host ('  ol    local fast chat    ollama ' + $script:AIREB_DEFAULT_MODEL) -ForegroundColor Yellow
    Write-Host '  olc   any local model    ollama  (olc <model> [claude args])'
    Write-Host '  ol1   deepseek pool      bridge :4000 deepseek'
    Write-Host '  ol2   mimo pool          bridge :4000 mimo'
    Write-Host '  ol3   best free pool     bridge :4000 opencode-best'
    Write-Host '  ol4   most capable free  bridge :4000 nemotron-ultra'
    Write-Host '  ol5   NIM most capable   :5015 nvidia/nemotron-3-ultra-550b-a55b'
    Write-Host '  ol6   NIM nemotron lightning (fast)   :5015 nvidia/nemotron-3.5-lightning-30b-a3b'
    Write-Host '  oln   NIM fastest        :5015 nvidia/nemotron-3.5-lightning-30b-a3b'
    Write-Host '  olg   coder pool         bridge :4000 kimi-code'
    Write-Host '  claude real Anthropic default models (no proxy)'
    Write-Host '  oll   lane reference     this table'
    Write-Host '  ols   stop everything    stop-aireb.ps1 (-Force overrides live sessions)'
    Write-Host ' ----------------------------------------------------------------'
    Write-Host (' kit root: ' + $script:AIREB_ROOT) -ForegroundColor DarkGray
    Write-Host ''
}

function claude {
    # Plain `claude` = the real Anthropic default models via the claude.ai login.
    # No local proxy, no ANTHROPIC_BASE_URL override (ol/ol1..ol6 are the local-model lanes).
    $claudeCmd = Resolve-AirebClaude
    if (-not $claudeCmd) { Write-Host 'AI-Rebuild: claude.exe not found on PATH' -ForegroundColor Red; return }
    Save-AirebEnv
    try {
        foreach ($n in @('ANTHROPIC_BASE_URL','ANTHROPIC_AUTH_TOKEN','ANTHROPIC_API_KEY','ANTHROPIC_MODEL','ANTHROPIC_CUSTOM_MODEL_OPTION','ANTHROPIC_DEFAULT_SONNET_MODEL','ANTHROPIC_DEFAULT_OPUS_MODEL','ANTHROPIC_DEFAULT_HAIKU_MODEL','ANTHROPIC_SMALL_FAST_MODEL','CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC','ENABLE_TOOL_SEARCH','CLAUDE_CODE_MAX_CONTEXT_TOKENS')) { [Environment]::SetEnvironmentVariable($n, $null, 'Process') }
        $nativeArgs = ConvertTo-AirebNativeArgs $args
        & $claudeCmd.Source @nativeArgs
    }
    finally { Restore-AirebEnv }
}

function Test-AirebOneShot {
    $fn = $args[0]
    $q = 'What is 2+3? Reply with the number only.'
    if ($args.Count -gt 1) { $q = $args[1] }
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $out = & $fn -p $q 2>&1
    $sw.Stop()
    $text = ($out | Out-String).Trim()
    $last = ($text -split "`r?`n" | Select-Object -Last 1)
    Write-Host ('[' + $fn + '] ' + [math]::Round($sw.Elapsed.TotalSeconds,1) + 's -> ' + $last)
    return $text
}

