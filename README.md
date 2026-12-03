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
```powershell
git clone https://github.com/Michaelunkai/ol-local-claude.git
cd ol-local-claude
# run from an ELEVATED PowerShell:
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

## Files
```
runtime/
  ol-shim.cjs            # inner proxy: thinking handling, nudge/crash recovery, live meter, PowerShell-$ fix
  ol-shim-guard.cjs      # front proxy on :21435: re-serialize SSE, never error-status, replay on crash
  ol-statusline.mjs      # live tok/s status line (reads ol-tps.json)
  ol-llama.json          # llama.cpp launch args (engine, context, MTP, priority, load mode)
  ol-local-settings.json # Claude Code settings for the lane (context window, output, status line, bypass)
  ol-settings.json       # lean-mode fallback settings
  ol-mcp.json            # registers the 'olweb' web-search MCP
  websearch-mcp.mjs      # web_search / web_fetch MCP (zero-dep)
  aireb-search.cjs       # search backend (headless Google via Edge, Brave/Bing, Tavily)
  aireb-search-daemon.cjs# optional search daemon (:4017)
  aireb-lanes.ps1        # the `ol` function + lane helpers (dot-sourced from your profile)
installer/
  install.ps1            # one-shot installer
```

## Limits / not included (honest)
- **The 20.2 GB model and GPU binaries are NOT in this repo** (GitHub file-size limits). The installer downloads them.
- **Secrets are not included.** Your Tavily key is prompted for and stored locally in `...\credentials\Tavily\api.txt`; it is never committed.
- **Vision** needs `qwen3.6-35b-a3b-mmproj-F16.gguf` placed in `...\llama.cpp\models\` (optional — text works without it).
- **Not validated on a clean machine from zero** — the author has one working box; the installer is built from that setup's exact files and the known install steps, but a fresh-Windows run may surface a prerequisite (driver/winget) that needs a manual nudge.
- `aireb-lanes.ps1` is the reference box's full lane file; the installer only wires the `ol` path. Other lanes it defines may reference tools not in this repo.
