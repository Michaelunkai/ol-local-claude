# ol — local-model Claude Code lane

Run **Claude Code** against a fully-local, uncensored model (`huihui-qwen3.6-35b-a3b:q4_k`) served by
**llama.cpp** with MTP speculative decoding, behind a never-stall proxy, with a live tok/s status line and
client-side web search. One command (`ol`) launches the whole stack.

This repo rebuilds the entire setup on a Windows 11 machine from scratch.

---

## What you get
- **Local model**: `huihui-qwen3.6-35b-a3b:q4_k` (~20.2 GB, 35B MoE / 3B active), served by llama.cpp (`-c 131072`, MTP speculative decoding, `--prio 1`, full-RAM load). ~85–100 tok/s under load on the reference machine.
- **Never-stall proxy**: `ol-shim-guard.cjs` (front, :21435) → `ol-shim.cjs` (:21437) → llama.cpp (:21439). Re-serializes every SSE frame (no "response stream was malformed"), retries/replays crashes internally, and returns a clean "resend" message instead of any error status — so Claude Code never shows `API error / check your network`.
- **Live status line**: real-time tok/s, token count, and session Σ, fed by every generation (main agent + sub-agents).
- **Web search** for the lane via a zero-dependency MCP (`websearch-mcp.mjs` → `aireb-search.cjs`): headless Google (Edge), Brave/Bing fallback, optional Tavily.
- **PowerShell shortcut** `ol` that starts everything and launches Claude Code on the local model with `bypassPermissions`.

## Requirements (honest)
| Need | Why |
|---|---|
| **NVIDIA GPU, 16 GB VRAM class** (tuned on RTX 5080) + recent driver | The CUDA runtime ships in the llama.cpp zip. Without an NVIDIA GPU the model still runs but **CPU-only and slow** — the 50+ tok/s target needs the GPU. |
| ~45 GB free disk | model 20.2 GB + blobs + binaries |
| 32 GB+ RAM (64 GB recommended), pagefile ON | the model is loaded fully into RAM (`--load-mode none`) |
| Internet (first install only) | downloads Node, Ollama, Claude Code, llama.cpp, the model |

> The config is tuned for the reference hardware (RTX 5080 16 GB + Ryzen 9800X3D). On very different GPUs you may need to adjust `-c` (context) or thread count in `runtime/ol-llama.json`.

## Install
One line, from any PowerShell (it self-elevates to Administrator):
```powershell
irm https://raw.githubusercontent.com/Michaelunkai/ol-local-claude/master/installer/install.ps1 | iex
```
or from a clone:
```powershell
git clone https://github.com/Michaelunkai/ol-local-claude.git
cd ol-local-claude
.\installer\install.ps1
```
Options:
```powershell
.\installer\install.ps1 -Root 'D:\ai'          # custom install root (all paths rewritten)
.\installer\install.ps1 -TavilyKey 'tvly-...'  # preload web-search key (optional)
.\installer\install.ps1 -SkipModel             # install everything except the 20 GB pull
```
The installer: installs Node + Ollama + Claude Code (via winget/npm), downloads the llama.cpp CUDA build,
deploys the config/runtime files (rewriting paths to your chosen root), pulls the model, wires your
PowerShell profile so `ol` exists, and runs a sanity check.

**Idempotent** — it detects and **skips anything already installed** (Node, Ollama, Claude Code, the llama.cpp
build, the model, the profile line), so it's safe on a fresh Windows *or* on a machine that already has some of
the pieces. Re-run it any time.

Default install root is `F:\backup` if an `F:` drive exists (exact replica of the reference box), otherwise `C:\ai-ol`.

## Use
Open a **new** PowerShell window:
```powershell
ol
```
First launch starts llama.cpp (loads the 20 GB model, ~15–30 s), then opens Claude Code on the local model.

## ol2 — best non-uncensored model (gpt-oss:20b)
```powershell
irm https://raw.githubusercontent.com/Michaelunkai/ol-local-claude/master/installer/install-ol2.ps1 | iex
ol2
```
`ol2` is the same direct lane as `ol`, pinned to **gpt-oss:20b** (OpenAI open model, MXFP4 ~13 GB). It fits a 16 GB GPU fully
(`-fitt 128 -ub 1024` keeps every tensor on the GPU) = **~176–178 tok/s** on an RTX 5080, with strong native tool calling
(`gpt-oss-harmony.jinja` makes llama-server parse harmony output into tool calls). `install-ol2.ps1` runs `install.ps1 -SkipModel`
(no 20 GB uncensored pull), deploys `ol2-llama.json` + the template, and pulls gpt-oss:20b only if missing — a re-run is a no-op.
One GPU = one model: switching between `ol` and `ol2` restarts the engine with the right model. Engine ports are picked
automatically when the preferred one is taken, and every argument reaches claude.exe intact on Windows PowerShell 5.1.

## Files
```
runtime/
  ol-shim.cjs            # inner proxy: thinking handling, nudge/crash recovery, live meter, PowerShell-$ fix
  ol-shim-guard.cjs      # front proxy on :21435: re-serialize SSE, never error-status, replay on crash
  ol-statusline.mjs      # live tok/s status line (reads ol-tps.json)
  ol-llama.json          # llama.cpp launch args (engine, context, MTP, priority, load mode)
  ol2-llama.json         # ol2 engine args (gpt-oss:20b, full-GPU fit, harmony template)
  gpt-oss-harmony.jinja  # gpt-oss chat template (tool calls)
  ol-local-settings.json # Claude Code settings for the lane (context window, output, status line, bypass)
  ol-settings.json       # lean-mode fallback settings
  ol-mcp.json            # registers the 'olweb' web-search MCP
  websearch-mcp.mjs      # web_search / web_fetch MCP (zero-dep)
  aireb-search.cjs       # search backend (headless Google via Edge, Brave/Bing, Tavily)
  aireb-search-daemon.cjs# optional search daemon (:4017)
  aireb-lanes.ps1        # the `ol` function + lane helpers (dot-sourced from your profile)
installer/
  install.ps1            # one-shot installer
  install-ol2.ps1        # one-shot ol2 installer (base -SkipModel + gpt-oss:20b)
```

## App building (appforge)
`appforge` is the app-building toolkit the `ool` lane uses to create, verify and install real apps (source:
`runtime/appforge/`, deployed to `<root>\AI\aireb-tools\appforge`; wrappers `appforge.cmd` and `appforge` in `~\.local\bin`).
An app is done only when it is real, verified against the user's demands, and installed if asked.

- `appforge plan "<request>"` picks the kind and drafts `DEMANDS.md`
- `appforge new <kind> "<Name>"` scaffolds a known-good project with icons
- `appforge verify [dir]` runs toolchain, smells, build, tests, run/smoke and demand checks; ends in `VERDICT: PASS`/`FAIL`
- `appforge install [dir]` refuses unless verify passed; installs, re-checks, rolls back on failure
- `appforge release [dir]` makes a signed APK/AAB or a portable zip plus setup.exe

Kinds: android-webview, android-compose, android-java, flutter-app, python-gui, python-qt, python-game,
dotnet-winforms, dotnet-wpf, electron-app, java-gui, web-app, web-react, web-game, python-web, node-server,
python-cli, node-cli, rust-cli, go-cli, cpp-cmake, java-cli, dotnet-console, ps-module.

Shim gate: `runtime/ol-appgate.cjs` (deployed next to `ol-shim.cjs`) adds the APP LAW to app tasks, rewrites raw
`adb install` / `gradlew installDebug` to the appforge verbs, and refuses a "done" claim without a VERDICT line.
Off with `OL_SHIM_APPGATE=0`. Tests: `node --test runtime/ol-appgate.test.cjs`.

## What the installer handles for you
- **Self-elevates** to Administrator.
- Installs **winget** (if missing), **Node.js**, **Ollama**, **Claude Code** — skipping any already present.
- Downloads the **llama.cpp CUDA build** and the **vision mmproj** from this repo's [Release](https://github.com/Michaelunkai/ol-local-claude/releases/tag/assets-v1) (self-contained; upstream llama.cpp is only a fallback).
- Pulls the **20.2 GB model** from the Ollama registry (skips if already pulled).
- Best-effort installs the **NVIDIA driver** if an NVIDIA GPU is present without one.
- Deploys all configs (rewriting paths to your root), wires your profile, and runs an **end-to-end smoke test** — it actually starts llama.cpp on the model and generates tokens, so a successful run is proof the stack works.

## The only real limits (honest)
- **You must have an NVIDIA GPU** (16 GB VRAM class for the 50+ tok/s target). No script can add GPU hardware; without one the model runs CPU-only and slow.
- **Secrets are never committed.** Your Tavily key is prompted and stored locally only; web search still works without it (Google/Brave/Bing).
- The **20.2 GB model** is pulled from the Ollama registry (too large to host as a release asset) — this is a normal `ollama pull`, not a gap.
- `aireb-lanes.ps1` is the reference box's full lane file; the installer wires only the `ol` path.

SPEED (2026-12-04, user order 'make every aspect of it as fast as possible ... less than 30 seconds'): ol-shim.cjs fixDriveScan rewrites any whole-drive listing the model emits (Get-ChildItem/gci/dir/ls on F:\ C:\ /f /mnt/f /cygdrive/f with -Recurse or -Depth N, ls -R in any flag group, dir /s, tree, find without -maxdepth) to a TOP-LEVEL listing before it runs - a drive is millions of files and even -Depth 1 floods the context so the model re-runs it. The lane's --append-system-prompt SPEED rule says the same. Proof: ol2 -p 'list everything I currently have in my F drive.' answers with the real F:\ folders in under 30 s.

SPEED 2 (2026-12-04): (a) WARM WINDOW - after an ol/ol2 call the local stack (llama-server + ol-shim) stays loaded OL_WARM_MIN idle minutes (default 15; 0 = stop at exit) via F:\backup\AI\aireb-tools\ol-warm-until.txt, honored by ol-reaper.ps1 - a cold model load cost ~40 s per call. (b) ol-shim forces the final answer when the SAME tool call succeeded twice in a row (OL_SHIM_SAME_OK=0 disables). (c) the drive-scan cap also covers first-level folders (F:\backup) unless -Filter/-Include/-Depth/find -name narrow it. (d) Bash /mnt/x is mapped to /x (Git Bash mount; C:\Program Files\Git\mnt\f is NOT the F: drive). (e) the lane prompt forbids answering with a question back.

SPEED 3 (2026-12-04, ralp t8speed16/17): Claude Code Glob = ripgrep walking the WHOLE tree even for pattern '*' (drive root = 20 s timeout x2, 100 s run). ol-shim.cjs now turns any drive-root Glob (path F:\ or /f or pattern F:/**) into a PowerShell top-level Get-ChildItem block (start event held, renamed Glob->PowerShell) + answer-now note. Measured after: ol2 'list everything I currently have in my F drive' 20s/13s/20s, 3/3 under 30 s.

STOP + ROOT WRITE (2026-12-04, ralp boxes 11-12, user: 'Every single possible operation will always be permitted ... stop and not get stuck in non-necessary loops'): (a) Claude Code Write to a file directly on a drive root (E:\x.txt) failed 'EPERM: operation not permitted, mkdir E:\' -> ol-shim.cjs fixRootWrite turns it into a PowerShell base64 [IO.File]::WriteAllText. (b) a read-only request (list/show/find/count/check/read/get/scan) that ran its tools and answered is DONE: the shim never nudges it on (that nudge caused the extra Write/Read loop); claimsDone also accepts created/wrote/saved/updated/deleted/... so a finished write is not repeated.

### 2026-12-04 (ralp 20261204-0226) - OL SPEED + MALFORMED-STREAM FIX + OL PARITY WRAPPERS
- Malformed-stream fix: llama-server can emit an SSE `error` event mid-stream (`bad allocation`) and die, which Claude Code showed as `API Error: The response stream was malformed`. ol-shim.cjs now never forwards it: the stream counts as lost -> engine respawn + replay. `message_delta` is held until its `message_stop`, so the client never sees content blocks after a delta. ol-shim-guard.cjs re-serializes every SSE frame.
- Logs never hold secrets: shim and guard redact API keys/tokens before any log write (box 74).
- Repeat-failure guard: a tool that failed twice with the same error (once for "not available"-type errors) is removed for the rest of the session and the model is told to use its other tools.
- When no `start_computer` tool is connected, the CLAUDE.md "Own screen for GUI/browser work" rule is cut from the context (it sent the local model into Skill/ToolSearch loops).
- Speed: ol-llama.json uses `--spec-type draft-mtp,ngram-mod` (MTP heads + n-gram reuse), `-ub 1024`, `-fitt 128`.
- ol parity with ol2/normal claude: `ol.cmd` / `ol.ps1` wrappers in `~/.local/bin` run the `ol` function from any cmd / PowerShell 5.1 / pwsh; aireb-lanes.ps1 adds an `ol` doctor and puts python on the lane PATH.
- Installer: install.ps1 deploys ol.cmd/ol.ps1 to `~\.local\bin`; fixed lane-file destination check (`-contains`; lane files now land in AI-Rebuild).
- Repo sync rule unchanged: verify, copy into repo runtime/, commit+push (https://github.com/Michaelunkai/ol-local-claude).
- Shim stats: `ol-stats.cmd` / `ol-stats.cjs [N] [logfile]` (in aireb-tools) print per-request ttft, tok/s and token counts from the shim log; installed with the runtime files.
- Guard JSON repair (box 40/75): ol-shim-guard.cjs repairs every held tool_use block's JSON before it reaches Claude Code, so a truncated tool call no longer yields "API Error: The response stream was malformed".
