// ol-shim.cjs - pass-through between Claude Code (ol lane) and Ollama.
// 1. Requests WITHOUT a `thinking` field (goal verifier, titles, summaries) get
//    {type:'disabled'}: Ollama otherwise thinks by default and returns EMPTY text.
//    The main agent loop sends its own thinking field and passes untouched.
// 2. On those requests (and any with thinking disabled by the client) an empty/leaked <think>...</think> is stripped from the text
//    (JSON and SSE), so verifier JSON parses.
// 3. Output budget capped (Claude Code asks 64000; with a 64K window that overflows).
// 4. Qwen-recommended agentic sampling (temperature 0.6, top_p 0.95, top_k 20).
// 5. Never stuck / never "API error - retrying" (user demands 2026-12-02): upstream connect
//    errors (Ollama stopped/crashed) restart the tuned Ollama and retry; 5xx before any byte
//    and a header stall (no response in OL_SHIM_STALL_MS, default 240000) are retried
//    in the shim, so Claude Code only ever sees the good answer.
// Usage: node ol-shim.cjs [listenPort=21435] [targetPort=21434]   (OL_SHIM_LOG=<file> logs)
'use strict';
const http = require('http');
const fs = require('fs');
const LISTEN = +(process.argv[2] || 21435);
const TARGET = +(process.argv[3] || 21434);
// Always log (capped 2 MB, rolled to .1): a stall must always be diagnosable afterwards.
const LOG = process.env.OL_SHIM_LOG || (require('os').tmpdir() + '/ol-shim.log');
try { if (fs.statSync(LOG).size > 2e6) fs.renameSync(LOG, LOG + '.1'); } catch (e) { }
const NL = '\n', SEP = '\n\n';
const THINK = /^\s*<think>[\s\S]*?<\/think>\s*/;
const { spawn } = require('child_process');
// 2026-12-09 appforge (user: the local model installed an EMPTY Android app): app tasks get the APP LAW in the system
// prompt, raw `adb install` / `gradlew installDebug` are rewritten to the verifying `appforge install-apk|install`, and an
// app task may not end its turn before an appforge VERDICT PASS (doneNudge). Off: OL_SHIM_APPGATE=0.
let APPGATE = null;
try { if (process.env.OL_SHIM_APPGATE !== '0') APPGATE = require(require('path').join(__dirname, 'ol-appgate.cjs')); } catch (e) { APPGATE = null; }
const appText0 = (j) => { try { const u = (j.messages || []).find((m) => m.role === 'user'); if (!u) return ''; const c = Array.isArray(u.content) ? u.content : [{ type: 'text', text: String(u.content || '') }]; return c.filter((b) => b && b.type === 'text' && !/^\s*<system-reminder>/.test(b.text || '')).map((b) => b.text).join(' '); } catch (e) { return ''; } };
const STALL =+(process.env.OL_SHIM_STALL_MS || 120000);   // no response headers -> retry
const IDLE = +(process.env.OL_SHIM_IDLE_MS || 90000);
const PING = +(process.env.OL_SHIM_PING_MS || 10000);     // ralp D32: SSE ping to Claude Code whenever the stream is quiet this long (never silent)      // silent mid-response -> re-ask inside the shim (never overloaded_error, ralp D17)
const MAXTRY = +(process.env.OL_SHIM_TRIES || 6);
const THINK_MAX = +(process.env.OL_SHIM_THINK_MAX || 32000);   // ~8k thinking tokens (~45 s) -> answer without thinking
const RUN_TRIES = +(process.env.OL_SHIM_RUN_TRIES || 2);
const OLLAMA_EXE = process.env.OL_OLLAMA_EXE || 'F:/backup/windowsapps/installed/ollama/ollama.exe';
// 2026-12-03 engine switch: OL_ENGINE=llama -> TARGET is the upstream llama.cpp server (ol-llama.json: MTP speculative
// decoding, vision projector in RAM). Health = /health, launcher = llama-server, thinking off = chat_template_kwargs.
const ENGINE = String(process.env.OL_ENGINE || 'ollama').toLowerCase();
let LCFG = null; try { LCFG = JSON.parse(fs.readFileSync(process.env.OL_LLAMA_CFG || 'F:/backup/AI/aireb-tools/ol-llama.json', 'utf8').replace(/^\uFEFF/, '')); } catch (e) { }
const LLAMA = ENGINE === 'llama' && !!LCFG && !!process.env.OL_LLAMA_MODEL;
const ping = () => new Promise((ok) => { const r = http.get({ host: '127.0.0.1', port: TARGET, path: LLAMA ? '/health' : '/api/version', timeout: 2000 }, (x) => { x.resume(); ok(x.statusCode === 200); }); r.on('error', () => ok(false)); r.on('timeout', () => { r.destroy(); ok(false); }); });
const unloadAll = async () => { if (LLAMA) return; try { const ps = await new Promise((ok) => { const r = http.get({ host: "127.0.0.1", port: TARGET, path: "/api/ps", timeout: 3000 }, (x) => { let d = ""; x.on("data", (c) => d += c); x.on("end", () => { try { ok(JSON.parse(d).models || []); } catch (e) { ok([]); } }); }); r.on("error", () => ok([])); r.on("timeout", () => { r.destroy(); ok([]); }); });
  for (const m of ps) { await new Promise((ok) => { const body = JSON.stringify({ model: m.name, keep_alive: 0 }); const r = http.request({ host: "127.0.0.1", port: TARGET, path: "/api/generate", method: "POST", headers: { "content-type": "application/json", "content-length": Buffer.byteLength(body) }, timeout: 15000 }, (x) => { x.resume(); x.on("end", ok); }); r.on("error", ok); r.on("timeout", () => { r.destroy(); ok(); }); r.end(body); }); log("   OOM -> unloaded " + m.name); } } catch (e) { log("unloadAll " + e.message); } };
let starting = null;
const ensureOllama = () => starting || (starting = (async () => {
  if (await ping()) return true;
  if (LLAMA) {
    const a = ['--model', process.env.OL_LLAMA_MODEL, '--alias', process.env.OL_MODEL || 'local', '--port', String(TARGET)].concat(LCFG.mmproj && fs.existsSync(LCFG.mmproj) ? ['--mmproj', LCFG.mmproj] : [], LCFG.args || []);
    log(new Date().toISOString() + ' ensureLlama: upstream down -> starting llama-server ' + a.join(' '));
    try { let fd = 'ignore'; try { fd = fs.openSync(process.env.OL_LLAMA_LOG || 'F:/backup/AI/aireb-tools/llama-server.log', 'a'); } catch (x) { } const ch = spawn(LCFG.exe, a, { detached: true, stdio: ['ignore', fd, fd], windowsHide: true }); ch.on('error', (e) => log('spawn error ' + e.message)); ch.unref(); } catch (e) { log('spawn failed ' + e.message); }
    for (let i = 0; i < 240; i++) { if (await ping()) return true; await new Promise((r) => setTimeout(r, 500)); }
    return false;
  }
  const env = Object.assign({}, process.env, { OLLAMA_HOST: '127.0.0.1:' + TARGET, OLLAMA_CONTEXT_LENGTH: '131072', OLLAMA_FLASH_ATTENTION: '1',
    OLLAMA_KV_CACHE_TYPE: 'q8_0', OLLAMA_NUM_PARALLEL: '1', OLLAMA_MAX_LOADED_MODELS: '1', OLLAMA_KEEP_ALIVE: '-1', LLAMA_ARG_FIT_TARGET: process.env.OL_FIT_TARGET || '1536' }); // box13: llama-server adds ~882 MiB mmproj reserve to this (default 1024 -> 1906 = 41/42); 512 -> ~1394 fits 42/42
  { const pin = process.env.OL_MODEL || ''; let moe = process.env.OL_N_CPU_MOE || ''; if (!moe && /a3b.*q4_k|q4_k.*a3b/i.test(pin)) moe = /30b/i.test(pin) ? '10' : '18'; // ralp box39 demand [7]: MoE bigger than VRAM -> all layers on GPU, routed experts of first N layers in RAM (EVIDENCE/offload-tuning.md); OL_N_CPU_MOE=0 = old auto-fit
    if (moe && moe !== '0') { env.LLAMA_ARG_N_GPU_LAYERS = '999'; env.LLAMA_ARG_N_CPU_MOE = moe; } else { delete env.LLAMA_ARG_N_GPU_LAYERS; delete env.LLAMA_ARG_N_CPU_MOE; } }
  log(new Date().toISOString() + ' ensureOllama: upstream down -> starting tuned ollama serve');
  try { let fd = 'ignore'; try { fd = fs.openSync(process.env.OL_OLLAMA_LOG || 'F:/backup/AI/aireb-tools/ollama-serve.log', 'a'); } catch (x) { } const ch = spawn(OLLAMA_EXE, ['serve'], { env, detached: true, stdio: ['ignore', fd, fd], windowsHide: true }); ch.on('error', (e) => log('spawn error ' + e.message)); ch.unref(); } catch (e) { log('spawn failed ' + e.message); }
  for (let i = 0; i < 60; i++) { if (await ping()) return true; await new Promise((r) => setTimeout(r, 500)); }
  return false;
})().finally(() => { starting = null; }));
process.on('uncaughtException', (e) => { try { fs.appendFileSync(LOG || (require('os').tmpdir() + '/ol-shim-crash.log'), redact(new Date().toISOString() + ' uncaught ' + (e && e.stack)) + NL); } catch (x) { } }); // never die mid-session
let dropStreak = 0;   // consecutive main requests where the repeat guard fired (escalation)
// 2026-12-03 nudge-loop fix: nudges given per user request ACROSS Claude Code requests + the text-only answers that were nudged.
// Loop seen: "run echo X, reply with the output" -> answer "X" -> nudge -> Bash again -> answer "X" -> nudge ... forever.
const goalNudges = new Map();
// 2026-12-03 LIVE METER v2 (status line, ol-statusline.mjs reads ol-tps.json every second): one meter fed by EVERY upstream
// message stream (main, nudge/runaway/crash re-asks). Written every 250 ms while active:
//   phase prefill = waiting for the first token (wait_ms counts up), phase gen = tokens streaming,
//   tps = real-time rate over the last 2 s (0 when the stream stalls), tokens = this reply so far, total = all tokens this ol session.
// Token count = streamed deltas x ratio (ratio learned from the exact usage.output_tokens at each end, so multi-token deltas still count right).
const TPSF = process.env.OL_TPS_FILE || 'F:/backup/AI/aireb-tools/ol-tps.json';
const M = { act: 0, phase: 'idle', t0: 0, first: 0, n: 0, hist: [], total: 0, totalIn: 0, curIn: 0, seq: 0, ratio: 1, lastTps: 0, lastTok: 0, lastTtft: 0, lastAct: 0 };
try { const p = JSON.parse(fs.readFileSync(TPSF, 'utf8')); if (p && +p.total > 0) { M.total = +p.total; M.totalIn = +p.total_in || 0; M.lastTps = +p.last_tps || 0; M.lastTok = +p.last_tokens || 0; M.lastTtft = +p.ttft_ms || 0; } } catch (e) { }   // persist Σ session total + last-gen meter across a shim restart so the status line never looks reset to 0
let mTimer = null;
const mWrite = () => { try {
  const now = Date.now();
  if (M.act > 0 && M.lastAct && now - M.lastAct > 300000) { M.act = 0; M.phase = 'idle'; if (mTimer) { clearInterval(mTimer); mTimer = null; } }   // self-heal: a leaked request (meterEnd never fired) must never freeze the meter in a false "live" state
  while (M.hist.length && now - M.hist[0][0] > 2000) M.hist.shift();
  const tok = Math.round(M.n * M.ratio);
  let tps = 0; if (M.phase === 'gen' && M.hist.length) { const h0 = M.hist[0], dt = (now - h0[0]) / 1000; tps = dt >= 0.3 ? (M.n - h0[1]) * M.ratio / dt : (M.first && now - M.first > 300 ? tok / ((now - M.first) / 1000) : 0); }
  const out = JSON.stringify({ live: M.act > 0, phase: M.act > 0 ? M.phase : 'idle', tps: +tps.toFixed(1), tokens: tok, wait_ms: M.phase === 'prefill' ? now - M.t0 : 0,
    ttft_ms: M.lastTtft, last_tps: M.lastTps, last_tokens: M.lastTok, total: M.total + (M.act > 0 ? tok : 0), total_in: M.totalIn + (M.act > 0 ? M.curIn : 0), in_tokens: M.act > 0 ? M.curIn : 0, seq: ++M.seq, ts: now });
  // 2026-12-10 meter hardening: ATOMIC write (tmp + rename) so the status line never reads a half-written file (torn read = 'tok/s: -' flicker); direct write only if rename is refused
  try { fs.writeFileSync(TPSF + '.tmp', out); fs.renameSync(TPSF + '.tmp', TPSF); } catch (e2) { fs.writeFileSync(TPSF, out); }
} catch (e) { } };
const meterBegin = () => { M.act++; M.lastAct = Date.now(); if (M.act === 1) { M.phase = 'prefill'; M.t0 = Date.now(); M.first = 0; M.n = 0; M.hist = []; M.curIn = 0; } if (!mTimer) mTimer = setInterval(mWrite, 250); mWrite(); };
const meterEnd = (outTok) => { if (M.act <= 0) return; M.act--; if (M.act > 0) return;
  if (M.first) { const el = (Date.now() - M.first) / 1000; const tok = outTok && outTok > M.n * 0.5 ? outTok : Math.round(M.n * M.ratio);
    if (outTok && M.n) M.ratio = Math.max(1, Math.min(4, outTok / M.n));
    if (el > 0.2) M.lastTps = +(tok / el).toFixed(1); M.lastTok = tok; M.lastTtft = M.first - M.t0; M.total += tok; }
  M.totalIn += M.curIn; M.curIn = 0;
  M.phase = 'idle'; clearInterval(mTimer); mTimer = null; mWrite(); };
// upstream request with the meter attached (only /v1/messages, not count_tokens)
const mreq = (opts, cb) => {
  if (!/^\/v1\/messages(?!\/count_tokens)/.test(String(opts.path || ''))) return http.request(opts, cb);
  meterBegin(); let fin = false; const end = (o) => { if (!fin) { fin = true; meterEnd(o); } };
  const rq = http.request(opts, (r) => {
    const sse = r.statusCode === 200 && /event-stream/.test(String(r.headers['content-type'] || '')); let tl = ''; let gotIn = false;
    r.on('data', (c) => { const s = c.toString('utf8'); tl = (tl + s).slice(-2048); if (!sse) return;
      if (!gotIn) { const mi = s.match(/"input_tokens": ?(\d+)/); if (mi) { gotIn = true; M.curIn = +mi[1]; } }
      const k = (s.match(/"type": ?"content_block_delta"/g) || []).length; if (k) { const now = Date.now(); M.lastAct = now; if (!M.first) { M.first = now; M.phase = 'gen'; } M.n += k; M.hist.push([now, M.n]); } });
    const done = () => { const m = (tl.match(/"output_tokens": ?(\d+)/g) || []).pop(); end(m ? +m.split(':')[1] : 0); };
    r.on('end', done); r.on('close', done); r.on('error', done);
    cb(r);
  });
  rq.on('error', () => end(0)); rq.on('close', () => setTimeout(() => end(0), 100));
  return rq;
};
mWrite();
const GOAL_NUDGE_MAX = +(process.env.OL_SHIM_GOAL_NUDGES || 3);
// box 74: logs never hold secrets. Redact API keys/tokens before any write.
const redact = (s) => String(s)
  .replace(/sk-ant-[A-Za-z0-9_-]{8,}/g, 'sk-ant-[REDACTED]').replace(/\bsk-[A-Za-z0-9_-]{16,}/g, 'sk-[REDACTED]')
  .replace(/\b(Bearer|Basic)\s+[A-Za-z0-9._~+\/=-]{8,}/gi, '$1 [REDACTED]')
  .replace(/(x-api-key|api[_-]?key|authorization|auth[_-]?token|secret|password)(["']?\s*[:=]\s*["']?)(?!\[REDACTED)[^\s"',}]{6,}/gi, '$1$2[REDACTED]')
  .replace(/\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}/g, 'gh_[REDACTED]').replace(/\bgithub_pat_[A-Za-z0-9_]{20,}/g, 'gh_[REDACTED]')
  .replace(/\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/g, 'AKIA[REDACTED]').replace(/\bAIza[0-9A-Za-z_-]{30,}/g, 'AIza[REDACTED]')
  .replace(/\b[0-9a-fA-F]{32,}\b/g, '[REDACTED-HEX]')
  .replace(/\b(?=[A-Za-z0-9_-]*[A-Z])(?=[A-Za-z0-9_-]*[a-z])(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{40,}\b/g, '[REDACTED-TOKEN]');
const log = (s) => { if (LOG) try { fs.appendFileSync(LOG, redact(s) + NL); } catch (e) { } };
// fix D: a tool call written as text (Qwen XML or JSON inside <tool_call>) -> { name, input } when the name is a real tool
const parseFakeTool = (text, bodyX, escT) => {
  let names = [], tl = [];
  try { const j = JSON.parse(bodyX.toString('utf8')); tl = ((Array.isArray(j.tools) && j.tools.length) ? j.tools : escT) || []; names = tl.map((x) => x && x.name).filter(Boolean); } catch (e) { return null; }
  // d8x9 run1: <parameter=timeout>5000 -> "5000" string; coerce by the tool's input_schema (number/integer/boolean)
  const typed = (name, input) => { const t = tl.find((x) => x && x.name === name); const pr = (t && t.input_schema && t.input_schema.properties) || {};
    for (const k of Object.keys(input)) { const ty = pr[k] && pr[k].type, v = input[k]; if (typeof v !== 'string') continue;
      if ((ty === 'number' || ty === 'integer') && /^\s*-?\d+(\.\d+)?\s*$/.test(v)) input[k] = +v;
      else if (ty === 'boolean' && /^\s*(true|false)\s*$/i.test(v)) input[k] = /true/i.test(v); }
    return { name, input }; };
  if (!names.length) return null;
  const s = String(text || '');
  const fx = [...s.matchAll(/<function=([\w.-]+)>([\s\S]*?)(?:<\/function>|<\/tool_call>|$)/g)];
  for (let k = fx.length - 1; k >= 0; k--) {
    const name = fx[k][1]; if (!names.includes(name)) continue;
    const input = {};
    for (const p of fx[k][2].matchAll(/<parameter=([\w.-]+)>\n?([\s\S]*?)\n?<\/parameter>/g)) {
      let v = p[2]; if (/^\s*[\[{]/.test(v)) try { v = JSON.parse(v); } catch (e) { }
      input[p[1]] = v;
    }
    if (Object.keys(input).length) return typed(name, input);
  }
  const jx = [...s.matchAll(/<tool_call>\s*(\{[\s\S]*?\})\s*<\/tool_call>/g)];
  for (let k = jx.length - 1; k >= 0; k--) {
    try { const o = JSON.parse(jx[k][1]); const name = o.name; const input = o.arguments || o.input || o.parameters;
      if (names.includes(name) && input && typeof input === 'object') return { name, input }; } catch (e) { }
  }
  return null;
};

// ralp 20261206 box 1: shrink an over-context request so it fits n_ctx. Pass 1 shortens big text/tool_result blocks of
// all but the last 2 messages; pass 2+ drops the oldest turns (keeps messages[0], restarts at an assistant turn so
// tool_use/tool_result pairs stay matched). Returns a new Buffer or null when nothing more can be cut.
// ralp s3 box 6 (user: ool must answer ~10 s after sending): the big fixed prompt parts are slimmed DETERMINISTICALLY (same text every request =
// llama prompt-cache prefix stays valid): the deferred-tool name list (12 KB) -> one line per MCP server, the agent list (9 KB) and the skill list
// (11 KB) -> name + a short description, long built-in tool descriptions cut. ~94 KB -> ~55 KB per request. OL_SHIM_SLIM=0 turns it off.
const slimText = (s) => {
  if (typeof s !== 'string' || s.length < 3000) return s;
  const lines = s.split('\n'); const out = []; let mode = ''; let mcpLen = 0;
  for (let i = 0; i < lines.length; i++) {
    const L = lines[i];
    if (/^The following deferred tools are now available via ToolSearch/.test(L)) { mode = 'defer'; out.push(L); continue; }
    if (/^Available agent types for the Agent tool/.test(L)) { mode = 'agents'; out.push(L); continue; }
    if (/^The following skills are available for use with the Skill tool/.test(L)) { mode = 'skills'; out.push(L); continue; }
    // ralp s#2 box 2: MCP instruction bodies kept to 300 chars per server (~10 KB of fixed text)
    if (/^# MCP Server Instructions/.test(L)) { mode = 'mcp'; mcpLen = 0; out.push(L); continue; }
    if (mode === 'mcp') {
      if (/^## /.test(L)) { mcpLen = 0; out.push(L); continue; }
      if (/^# /.test(L)) { mode = ''; out.push(L); continue; }
      if (L.trim() === '') { out.push(L); continue; }
      if (mcpLen < 300) out.push(L.slice(0, 300 - mcpLen));
      mcpLen += L.length; continue;
    }
    if (mode && L.trim() === '') { mode = (mode === 'skills' && lines[i + 1] && /^- /.test(lines[i + 1])) ? 'skills' : ''; out.push(L); continue; }
    if (mode === 'defer') {
      const run = []; let k = i; while (k < lines.length && /^[A-Za-z0-9_.:-]+$/.test(lines[k])) run.push(lines[k++]);
      if (run.length) { const g = new Map(); const plain = [];
        for (const n of run) { const m = /^(mcp__.+?)__[^_].*$/.exec(n); if (m && n.indexOf('__', 5) > 0) { const p = n.slice(0, n.indexOf('__', 5) + 2); g.set(p, (g.get(p) || 0) + 1); } else plain.push(n); }
        out.push(...plain); for (const [p, c] of g) out.push(p + '* (' + c + ' tools)');
        out.push('(tool names collapsed per MCP server: call ToolSearch with a keyword query such as "' + (g.size ? [...g.keys()][0].split('__')[1] : 'seat') + ' click" to load the exact tools you need)');
        i = k - 1; continue; }
    }
    if (mode === 'agents' && /^- /.test(L)) { const m = /^- (\S+?): (.*?)(?: \(Tools:.*\))?$/.exec(L); out.push(m ? '- ' + m[1] : L); continue; }
    if (mode === 'skills' && /^- /.test(L)) { const m = /^- (\S+?)(?:: (.*))?$/.exec(L); out.push(m ? '- ' + m[1] : L); continue; }
    out.push(L);
  }
  return out.join('\n');
};
const slimReq = (j) => {
  if (process.env.OL_SHIM_SLIM === '0') return 0;
  const before = JSON.stringify(j).length;
  const fix = (m) => { if (typeof m.content === 'string') m.content = slimText(m.content); else if (Array.isArray(m.content)) for (const b of m.content) if (b && b.type === 'text') b.text = slimText(b.text); };
  if (Array.isArray(j.messages)) for (const m of j.messages) if (m) fix(m);
  if (typeof j.system === 'string') j.system = slimText(j.system); else if (Array.isArray(j.system)) for (const b of j.system) if (b && typeof b.text === 'string') b.text = slimText(b.text);
  if (Array.isArray(j.tools)) for (const t of j.tools) if (t && typeof t.description === 'string' && t.description.length > 2500) { const c = t.description.slice(0, 2500); const nl = c.lastIndexOf('\n'); t.description = (nl > 1200 ? c.slice(0, nl) : c) + '\n[description shortened]'; }
  return before - JSON.stringify(j).length;
};

const trimCtx = (buf, np, nc, pass) => {
  let j; try { j = JSON.parse(buf.toString('utf8')); } catch (e) { return null; }
  const ms = j.messages; if (!Array.isArray(ms) || ms.length < 2) return null;
  const total = buf.length; const tpb = np > 0 ? np / total : 0.3;                       // tokens per byte, measured on this body
  const target = (nc > 0 ? nc : 131072) * (0.80 - 0.08 * (pass - 1)) - (+j.max_tokens > 0 ? 0 : 0);
  const msgBytes = () => Buffer.byteLength(JSON.stringify(j.messages), 'utf8');
  const fixed = total - msgBytes(); const est = () => (fixed + msgBytes()) * tpb;
  const cut = (s, keep) => s.length > keep * 2 ? s.slice(0, keep) + '\n[ol-shim: ' + (s.length - keep * 2) + ' chars cut to fit the context]\n' + s.slice(-keep) : s;
  // ralp s3 box 9: an overflow with 'dropped 0 msgs' (16:14 log: 540 KB -> 376 KB -> still 107k tok > 32k) = bulk in image/document blocks, which the
  // text cuts below never touch -> replace them first by a short text note (also inside tool_result content).
  const stripBin = (arr) => { for (let i = 0; i < arr.length; i++) { const b = arr[i]; if (!b || typeof b !== 'object') continue;
    if (b.type === 'image' || b.type === 'document') arr[i] = { type: 'text', text: '[ol-shim: ' + b.type + ' removed to fit the context]' };
    else if (b.type === 'tool_result' && Array.isArray(b.content)) stripBin(b.content); } };
  if (est() > target) for (const m of ms) if (m && Array.isArray(m.content)) stripBin(m.content);
  for (const keep of [2000, 800, 300]) {
    if (est() <= target) break;
    for (let i = 0; i < ms.length - 2; i++) { const m = ms[i]; if (!m) continue;
      if (typeof m.content === 'string') m.content = cut(m.content, keep * 2);
      else if (Array.isArray(m.content)) for (const b of m.content) { if (!b) continue;
        if (b.type === 'text' && typeof b.text === 'string') b.text = cut(b.text, keep * 2);
        if (b.type === 'thinking') { b.thinking = ''; }
        if (b.type === 'tool_result') { if (typeof b.content === 'string') b.content = cut(b.content, keep); else if (Array.isArray(b.content)) for (const x of b.content) if (x && x.type === 'text' && typeof x.text === 'string') x.text = cut(x.text, keep); }
        if (b.type === 'tool_use' && b.input) { const s = JSON.stringify(b.input); if (s.length > keep * 4) for (const k of Object.keys(b.input)) if (typeof b.input[k] === 'string' && b.input[k].length > keep) b.input[k] = cut(b.input[k], Math.floor(keep / 2)); } } }
  }
  let dropped = 0;
  while (est() > target && ms.length > 3) {
    let k = 2; while (k < ms.length - 1 && ms[k].role !== 'assistant') k++;   // remove ms[1..k-1], next kept is an assistant turn
    if (k >= ms.length - 1) break;
    dropped += k - 1; ms.splice(1, k - 1);
    if (ms[1] && ms[1].role !== 'assistant') break;
  }
  // messages[0] must be user and messages[1] assistant: if the first user message held tool_results whose tool_use is gone, turn them into text
  const strip = (m) => { if (m && Array.isArray(m.content)) m.content = m.content.map((b) => (b && b.type === 'tool_result') ? { type: 'text', text: '[earlier tool result] ' + (typeof b.content === 'string' ? b.content : Array.isArray(b.content) ? b.content.map((x) => (x && x.text) || '').join(' ') : '').slice(0, 1500) } : b); };
  strip(ms[0]);
  if (dropped) { const note = '[ol-shim: ' + dropped + ' older messages were removed to fit the model context. Continue the task from the latest messages.]';
    if (typeof ms[0].content === 'string') ms[0].content += '\n\n' + note; else if (Array.isArray(ms[0].content)) ms[0].content.push({ type: 'text', text: note }); }
  // ralp 20261206 box 6: still too big (overflow sits in the last 2 messages, the system prompt or one huge block) -> cut
  // EVERY text/tool_result block incl. the last two messages and the system prompt, by a keep size scaled to the target.
  if (est() > target) { const over = est() / Math.max(1, target);
    for (const keep of [4000, 1500, 600, 200]) { if (est() <= target) break; const k2 = Math.max(100, Math.floor(keep / over));
      for (const m of ms) { if (!m) continue;
        if (typeof m.content === 'string') m.content = cut(m.content, k2 * 2);
        else if (Array.isArray(m.content)) for (const b of m.content) { if (!b) continue;
          if (b.type === 'text' && typeof b.text === 'string') b.text = cut(b.text, k2 * 2);
          if (b.type === 'thinking') b.thinking = '';
          if (b.type === 'tool_result') { if (typeof b.content === 'string') b.content = cut(b.content, k2); else if (Array.isArray(b.content)) for (const x of b.content) if (x && x.type === 'text' && typeof x.text === 'string') x.text = cut(x.text, k2); }
          if (b.type === 'tool_use' && b.input) for (const kk of Object.keys(b.input)) if (typeof b.input[kk] === 'string' && b.input[kk].length > k2 * 2) b.input[kk] = cut(b.input[kk], k2); } }
      if (typeof j.system === 'string') j.system = cut(j.system, k2 * 4);
      else if (Array.isArray(j.system)) for (const b of j.system) if (b && typeof b.text === 'string') b.text = cut(b.text, k2 * 4);
    }
    if (est() > target && Array.isArray(j.tools)) for (const t of j.tools) if (t && typeof t.description === 'string' && t.description.length > 200) t.description = t.description.slice(0, 200);
  }
  const out = Buffer.from(JSON.stringify(j), 'utf8');
  if (out.length >= total) return null;
  log('   trimCtx pass ' + pass + ': ' + total + ' -> ' + out.length + ' bytes, dropped ' + dropped + ' msgs, est ' + Math.round(est()) + ' tok (target ' + Math.round(target) + ')');
  return out;
};

http.createServer((req, res) => {
  const chunks = [];
  req.on('data', (c) => chunks.push(c));
  req.on('end', () => {
    let body = Buffer.concat(chunks);
    if (process.env.OL_SHIM_DUMP && req.method === 'POST' && body.length > 5000) { try { global.__dumpN = (global.__dumpN || 0) + 1; require('fs').writeFileSync(process.env.OL_SHIM_DUMP + '.' + global.__dumpN + '.json', body); } catch (e) { } }   // ralp s3: debug - last big request body
    let injected = false, isMain = false, escTools = null, isCompact = false, ctxTrims = 0, appPump = false;  // appPump: app task -> mainPump (appforge done-gate) even with thinking off  // escTools: tools removed by an escalation in THIS request
    if (req.method === 'POST' && /\/v1\/messages/.test(req.url) && body.length) {
      try {
        const j = JSON.parse(body.toString('utf8'));
        // 2026-12-03 TOOL SEARCH for a local model (ENABLE_TOOL_SEARCH=true): do what Anthropic's API does server-side.
        // Claude Code sends only referenced deferred tools (defer_loading:true) and ToolSearch results as tool_reference
        // blocks; Ollama knows neither -> the old ToolSearch loop. Un-defer the referenced tools, drop the placeholder,
        // and turn each tool_reference into text, so every MCP tool/skill stays reachable without 30k tokens of schemas.
        if (Array.isArray(j.tools)) {
          let undef = 0, refs = 0;
          j.tools = j.tools.filter((t) => !(t && t.name === 'DeferredToolPlaceholder')).map((t) => { if (t && t.defer_loading) { const c = Object.assign({}, t); delete c.defer_loading; undef++; return c; } return t; });
          if (Array.isArray(j.messages)) for (const m of j.messages) if (m && Array.isArray(m.content)) for (const b of m.content) {
            if (b && b.type === 'tool_result' && Array.isArray(b.content) && b.content.some((x) => x && x.type === 'tool_reference')) {
              const names = b.content.filter((x) => x && x.type === 'tool_reference').map((x) => x.tool_name);
              b.content = b.content.filter((x) => x && x.type !== 'tool_reference');
              b.content.push({ type: 'text', text: 'Loaded tool(s): ' + names.join(', ') + '. They are now in your tool list with full parameter schemas - call them directly.' });
              refs += names.length;
            }
          }
          if (undef || refs) log('   tool search: un-deferred ' + undef + ' tool(s), expanded ' + refs + ' tool_reference(s)');
        }
        { const saved = slimReq(j); if (saved > 0) log('   slim: -' + saved + ' bytes of fixed prompt'); }
        const had = Object.prototype.hasOwnProperty.call(j, 'thinking');
        if (!had) { j.thinking = { type: 'disabled' }; injected = true; }
        else if (j.thinking && j.thinking.type === 'disabled') injected = true; // client-disabled: strip leaks too
        isMain = !!(j.stream && Array.isArray(j.tools) && j.tools.length); // the agent loop itself
        // appforge: an app-building task gets the APP LAW appended to the system prompt (stable per session = cache-friendly)
        if (isMain && APPGATE && Array.isArray(j.messages)) try {
          if (APPGATE.isAppTask(appText0(j))) {
            appPump = true;
            const law = '\n\n' + APPGATE.APP_LAW;
            if (typeof j.system === 'string') { if (j.system.indexOf(APPGATE.APP_LAW) < 0) j.system += law; }
            else if (Array.isArray(j.system)) { if (!j.system.some((b) => b && typeof b.text === 'string' && b.text.indexOf(APPGATE.APP_LAW) >= 0)) j.system.push({ type: 'text', text: APPGATE.APP_LAW }); }
            else j.system = APPGATE.APP_LAW;
            log('   APPGATE: app task -> APP LAW in system prompt');
          }
        } catch (e) { }
        // Repeat guard (ralp D9 23:24-23:38: Q2 model rewrote the same summary.txt 100+ times, goal never ended):
        // the last REP_N assistant turns all made the identical tool call -> tell it, in the tool_result turn, to move on.
        if (isMain && Array.isArray(j.messages)) try {
          const REP_N = +(process.env.OL_SHIM_REPEAT || 3);
          const sig = (m) => { const c = Array.isArray(m.content) ? m.content.filter((b) => b.type === 'tool_use') : []; return c.length ? JSON.stringify(c.map((b) => [b.name, b.input])) : null; };
          // the history itself teaches the loop (D9: note ignored with 40+ identical pairs in context) ->
          // drop earlier back-to-back duplicate tool-call/result pairs, keep the latest one
          let dropped = 0;
          const pureU = (u) => u && u.role === 'user' && Array.isArray(u.content) && u.content.length && u.content.every((x) => x.type === 'tool_result');
          for (let i = 0; i < j.messages.length; i++) {   // runs of >= REP_N identical assistant tool calls (each followed by a pure tool_result turn)
            const s = j.messages[i].role === 'assistant' && sig(j.messages[i]); if (!s) continue;
            let n = 1; while (j.messages[i + 2 * n] && pureU(j.messages[i + 2 * n - 1]) && j.messages[i + 2 * n].role === 'assistant' && sig(j.messages[i + 2 * n]) === s) n++;
            if (n >= REP_N) { j.messages.splice(i, 2 * (n - 1)); dropped += n - 1; }
          }
          if (dropped) log('   repeat guard: dropped ' + dropped + ' duplicate tool-call pairs from history');
          // fix E (d8x9 run1: broken b.ps1 run 30x, the note said "it succeeded") -> a failing repeated call gets its error quoted + fix-first order
          const lastR = (() => { const u = j.messages[j.messages.length - 1]; const r = u && u.role === 'user' && Array.isArray(u.content) ? u.content.filter((b) => b.type === 'tool_result').pop() : null; if (!r) return null;
            const t = typeof r.content === 'string' ? r.content : Array.isArray(r.content) ? r.content.map((b) => b.text || '').join(' ') : ''; return { err: !!r.is_error || /^\s*Exit code [1-9]|ParserError|Exception|\berror\b|not recognized|cannot find/i.test(t), t: t }; })();
          const moveOn = (n) => (lastR && lastR.err)
            ? '[ol-shim] You have now made this exact same tool call ' + n + ' times and it FAILED every time with the same error: ' + JSON.stringify(lastR.t.slice(0, 300)) + '. Running it again will fail again. Do NOT run it again as is: first fix the cause (rewrite the broken file with Write, or change the command), then run it once.'
            : '[ol-shim] You have now made this exact same tool call ' + n + ' times in a row; it already succeeded and repeating it changes nothing. Do NOT call it again. If a value you wrote was not produced by actually running a command, run that command now and use its real output. Otherwise continue with the next unfinished step of the goal, or, if every step is done, give your final answer now.';
          const asst = j.messages.filter((m) => m.role === 'assistant').slice(-REP_N).map(sig);
          const sameN = asst.length === REP_N && asst[0] && asst.every((s) => s === asst[0]);
          if ((dropped || sameN) && lastR && lastR.err) log('   repeat guard: repeated call FAILS -> fix-first note');
          // escalation (ralp D9 d8x5 run1: guard fired every request 12 min, notes ignored -> 900 s timeout):
          // ESC_N main requests in a row with the guard firing -> tools removed for this one turn = final answer forced
          dropStreak = (dropped || sameN) ? dropStreak + 1 : 0;
          const ESC_N = +(process.env.OL_SHIM_ESCALATE || 3);
          // SPEED (2026-12-04 ralp D8: ol2 re-ran the same successful F:\ listing 3-11x = 52-74 s instead of ~15): the SAME call twice in a row
          // that SUCCEEDED -> its result is already in context -> tools off for this turn right away (final answer forced; nudge path re-adds tools if work is left).
          { const nsig = (m) => { const c = Array.isArray(m.content) ? m.content.filter((b) => b.type === 'tool_use') : []; return c.length ? JSON.stringify(c.map((b) => [b.name, (b.input && typeof b.input.command === 'string') ? b.input.command.replace(/[|;]/g, ' ').split(/\s+/).filter(Boolean).map((t) => t.toLowerCase()).sort().join(' ') : b.input])) : null; };   // arg order ignored: '-Force -Path F:\' == '-Path F:\ -Force'
            const capped = lastR && !lastR.err && /\[ol-shim SPEED\]/.test(lastR.t);   // a capped drive scan already told it: answer now
            if (capped && process.env.OL_SHIM_SAME_OK !== '0') { dropStreak = ESC_N; log('   SPEED: capped scan result in hand -> answer now'); }
            const a2 = j.messages.filter((m) => m.role === 'assistant').slice(-2).map(nsig); if (process.env.OL_SHIM_SAME_OK !== '0' && a2.length === 2 && a2[0] && a2[0] === a2[1] && lastR && !lastR.err) { dropStreak = ESC_N; log('   SPEED: same successful tool call twice -> answer now'); } }
          // ralp box 17 (user 2026-12-04 screenshot: 4x 'fork(...) Error: Fork is not available inside a forked worker', each with a new description so the
          // repeat guard above never matched): a tool that FAILED twice with the same error (or once with a 'not available' error) is taken away for the
          // rest of the session's requests and the model is told to do that work directly with its other tools.
          // ralp box 5 (t20todo2: the CLAUDE.md rule 'Own screen for GUI/browser work: first call mcp__computer-use-mcp__start_computer' sent the local
          // model into Skill/ToolSearch/cu-up.ps1 loops when that MCP is not connected): when no start_computer tool exists, the rule is cut from the context.
          if (!(Array.isArray(j.tools) && j.tools.some((t) => t && /start_computer/.test(t.name || '')))) {
            const rx = /-?\s*Own screen for GUI\/browser work:[\s\S]*?(?:real apps or logins\.|$)/g;
            const cut = (x) => (typeof x === 'string' && x.includes('Own screen for GUI')) ? x.replace(rx, '- GUI apps you build: launch them with Start-Process (no computer-use session is available here).') : x;
            if (typeof j.system === 'string') j.system = cut(j.system); else if (Array.isArray(j.system)) for (const b of j.system) if (b && typeof b.text === 'string') b.text = cut(b.text);
            for (const m of j.messages) { if (typeof m.content === 'string') m.content = cut(m.content); else if (Array.isArray(m.content)) for (const b of m.content) if (b && b.type === 'text') b.text = cut(b.text); }
          }
          if (Array.isArray(j.tools) && process.env.OL_SHIM_FAILTOOL !== '0') {
            const nm = new Map(), cnt = new Map();
            for (const m of j.messages) if (Array.isArray(m.content)) for (const b of m.content) {
              if (b.type === 'tool_use') nm.set(b.id, b.name);
              else if (b.type === 'tool_result' && b.is_error) {
                const t = (typeof b.content === 'string' ? b.content : Array.isArray(b.content) ? b.content.map((x) => x.text || '').join(' ') : '').replace(/\s+/g, ' ').trim().slice(0, 160);
                const n = nm.get(b.tool_use_id); if (!n) continue;
                const k = n + '\u0000' + t; cnt.set(k, (cnt.get(k) || 0) + (/not available|not supported|no such tool|unknown tool|is not enabled|disabled/i.test(t) ? 2 : 1));
              }
            }
            const bad = new Map(); for (const [k, c] of cnt) if (c >= 2) { const [n, t] = k.split('\u0000'); if (!/^(Write|Edit|MultiEdit|Read|PowerShell|Bash|Glob|Grep|NotebookEdit)$/.test(n) && !bad.has(n)) bad.set(n, t); }   // core tools are never taken away
            if (bad.size) {
              const before = j.tools.length; j.tools = j.tools.filter((t) => !bad.has(t && t.name));
              if (j.tools.length < before) {
                const lu = j.messages[j.messages.length - 1];
                const why = [...bad].map(([n, t]) => n + ' (' + JSON.stringify(t.slice(0, 120)) + ')').join(', ');
                if (lu && lu.role === 'user' && Array.isArray(lu.content)) lu.content.push({ type: 'text', text: '[ol-shim] These tools keep failing and are now removed: ' + why + '. Do NOT try them again in any form (no fork, no agent, no other wrapper). Do the work yourself, directly, with Write / Edit / Read / PowerShell / Bash, then verify it with a real command.' });
                log('   FAILTOOL: removed ' + why.slice(0, 200));
              }
              if (!j.tools.length) { delete j.tools; delete j.tool_choice; }
            }
          }
          if (dropStreak >= ESC_N) {
            // d8x6r run1: tools off + isMain=false -> model printed fake <tool_call> text, nudge skipped, goal ended mid-way.
            // keep isMain; remember the tools so a fake-tool / not-done answer is re-asked WITH tools (nudge path).
            dropStreak = 0; escTools = j.tools; delete j.tools; delete j.tool_choice;
            const lu = j.messages[j.messages.length - 1];
            if (lu && lu.role === 'user' && Array.isArray(lu.content)) lu.content.push({ type: 'text', text: '[ol-shim] Tools are switched off for this one turn because the same tool call kept repeating. Answer in plain text only (no tool markup): if every step of the goal is done, give your final answer now; otherwise say which step is next' + ((lastR && lastR.err) ? ' and how you will fix the error ' + JSON.stringify(lastR.t.slice(0, 200)) + ' (rewrite the broken file first; do not run the same failing command again)' : '') + '.' });
            log('   repeat guard: escalation after ' + ESC_N + ' drop streaks -> tools removed for this turn');
          }
          if (dropped && asst.length && asst[asst.length - 1]) { const lu = j.messages[j.messages.length - 1]; if (lu && lu.role === 'user' && Array.isArray(lu.content)) { lu.content.push({ type: 'text', text: moveOn(dropped + 1) }); } }
          // fix F (d8x10 run1 + d10c: summary.txt got c.ps1:2026-01-03 / 2024-07-15 while every tool result said 2026-12-03):
          // the last Write holds a date/number never seen in any tool_result or user text -> note: run it, copy the real output.
          try { const la = j.messages[j.messages.length - 2], lu = j.messages[j.messages.length - 1];
            const w = la && la.role === 'assistant' && Array.isArray(la.content) ? la.content.filter((b) => b.type === 'tool_use' && /^(Write|Edit)$/.test(b.name) && b.input).pop() : null;
            if (w && lu && lu.role === 'user' && Array.isArray(lu.content)) {
              const txt = (c) => typeof c === 'string' ? c : Array.isArray(c) ? c.map((b) => b.type === 'tool_result' ? txt(b.content) : (b.text || '')).join(' ') : '';
              const seen = j.messages.filter((m) => m.role === 'user').map((m) => txt(m.content)).join(' ');
              const body = String(w.input.content || w.input.new_string || '');
              const toks = [...new Set(body.match(/\b\d{4}-\d{2}-\d{2}\b|\b\d{2,}\b/g) || [])].filter((t) => !seen.includes(t));
              if (toks.length && !/\.(ps1|py|js|cjs|mjs|sh|ts)$/i.test(String(w.input.file_path || ''))) {
                lu.content.push({ type: 'text', text: '[ol-shim] The file you just wrote (' + (w.input.file_path || '') + ') contains value(s) that never appeared in any tool output: ' + toks.slice(0, 8).join(', ') + '. You typed them. Do not type values: run the command now (Bash), then write the file again with the exact output of that run.' });
                log('   fix F: unseen values in ' + (w.input.file_path || 'Write') + ' -> ' + toks.slice(0, 8).join(','));
              } } } catch (eF) { log('   fix F error ' + eF.message); }
          const lastU = j.messages[j.messages.length - 1];
          if (j.tools && sameN && lastU && lastU.role === 'user' && Array.isArray(lastU.content)) {
            lastU.content.push({ type: 'text', text: moveOn(REP_N) });
            log('   repeat guard: same tool call x' + REP_N + ' -> move-on note ' + asst[0].slice(0, 120));
          }
        } catch (x) { }
        // ralp 20261206 box 2: Claude Code /compact ("summarization produced empty response"): the summary request must
        // always come back as TEXT. A thinking model can spend the whole budget thinking and return no text block ->
        // force thinking off for the summary request and give it a real output budget.
        try { const lm = j.messages && j.messages[j.messages.length - 1]; const lt = lm ? (typeof lm.content === 'string' ? lm.content : Array.isArray(lm.content) ? lm.content.map((x) => (x && x.text) || '').join(' ') : '') : '';
          if (/detailed summary of the conversation|summary of the conversation so far|create a (detailed |concise )?summary|<summary>/i.test(lt)) {
            j.thinking = { type: 'disabled' }; if (LLAMA) j.chat_template_kwargs = Object.assign({}, j.chat_template_kwargs, { enable_thinking: false });
            if (!(j.max_tokens >= 8192)) j.max_tokens = 8192; isCompact = true; injected = true; log('   COMPACT request -> thinking disabled, max_tokens ' + j.max_tokens);
          } } catch (xc) { }
        const cap = +(process.env.OL_SHIM_MAXTOK || 16384);
        if (!(j.max_tokens > 0) || j.max_tokens > cap) j.max_tokens = cap;
        if (j.thinking && j.thinking.budget_tokens && j.thinking.budget_tokens >= j.max_tokens) j.thinking.budget_tokens = Math.floor(j.max_tokens / 2);
        j.temperature = +(process.env.OL_SHIM_TEMP || 0.6); j.top_p = 0.95; j.top_k = 20;
        if (LLAMA && j.thinking && j.thinking.type === 'disabled') j.chat_template_kwargs = Object.assign({}, j.chat_template_kwargs, { enable_thinking: false });   // llama.cpp ignores thinking:disabled
        log(new Date().toISOString() + ' ' + req.url + ' model=' + j.model + ' max_tokens=' + j.max_tokens +
          ' thinking=' + (had ? JSON.stringify(j.thinking) : 'ABSENT->disabled') + ' stream=' + !!j.stream);
        if (process.env.OL_SHIM_DUMP && isMain) try { const ms = j.messages || []; fs.appendFileSync(process.env.OL_SHIM_DUMP, new Date().toISOString() + ' msgs=' + ms.length + ' tail=' + JSON.stringify(ms.slice(-2)).slice(-1500) + NL); } catch (x) { }
        try { if (isMain && fs.existsSync(__dirname + '/ol-shim-dumpfull.flag')) fs.writeFileSync(__dirname + '/ol-shim-lastreq.json', JSON.stringify(j)); } catch (x) { }
        // 2026-12-07: template raises 'Conflicting thinking settings: enable_thinking=false with reasoning_effort=high' (HTTP 500 on every retry).
        // Thinking off wins: drop every effort setting the client sent so the two never disagree.
        if (j.chat_template_kwargs && j.chat_template_kwargs.enable_thinking === false) { delete j.reasoning_effort; delete j.output_config; delete j.chat_template_kwargs.reasoning_effort; }
        // 2026-12-08: template supports only low/high/xhigh -> HTTP 400 on 'medium' (/goal). Map unsupported levels.
        { const fx = (v) => (v === 'medium' ? 'high' : (v === 'max' ? 'xhigh' : (v === 'minimal' || v === 'none' ? 'low' : v)));
          if (typeof j.reasoning_effort === 'string') j.reasoning_effort = fx(j.reasoning_effort);
          if (j.output_config && typeof j.output_config.effort === 'string') j.output_config.effort = fx(j.output_config.effort);
          if (j.chat_template_kwargs && typeof j.chat_template_kwargs.reasoning_effort === 'string') j.chat_template_kwargs.reasoning_effort = fx(j.chat_template_kwargs.reasoning_effort); }
        body = Buffer.from(JSON.stringify(j), 'utf8');
      } catch (e) { /* not JSON: forward as-is */ }
    }
    const headers = Object.assign({}, req.headers, { host: '127.0.0.1:' + TARGET, 'content-length': body.length });
    const t0 = Date.now();
    let tries = 0, gone = false, cur = null, imgStripped = false, confFixed = false, jinjaN = 0;
    // Client gone (Esc / new user message / Claude retry): abort the upstream at once so
    // Ollama (NUM_PARALLEL=1) frees its only slot - otherwise the next request queues behind
    // a generation nobody reads and the spinner sits with no progress.
    res.on('close', () => { gone = true; if (cur && !res.writableFinished) { log('   client closed -> abort upstream ' + req.url); try { cur.destroy(); } catch (e) { } } });
    // 2026-12-07 ralp: ONE rule for every re-ask body - thinking off wins, every effort setting dropped (template raises 'Conflicting thinking settings' otherwise, HTTP 500 each retry).
    const thinkOffClean = (j) => { try { j.thinking = { type: 'disabled' }; j.chat_template_kwargs = Object.assign({}, j.chat_template_kwargs, { enable_thinking: false }); delete j.reasoning_effort; delete j.output_config; delete j.chat_template_kwargs.reasoning_effort; } catch (e) { } return j; };
    const retry = async (why) => {
      tries++; log('   retry ' + tries + '/' + MAXTRY + ' ' + req.url + ' because ' + why);
      // 2026-12-07: a Jinja/template exception is deterministic (same body -> same 500): 2 tries, then the plain message at once, never 18.
      if (/Jinja Exception|While executing/i.test(String(why)) && ++jinjaN >= 2) tries = Math.max(tries, 3 * MAXTRY);
      if (gone) return;
      // ralp D34: never an HTTP error to Claude Code (it shows 'API error - retrying'). Past MAXTRY keep re-asking inside the shim
      // (Ollama restarted by ensureOllama, 3 s backoff) until it answers or the client itself goes away.
      if (tries >= MAXTRY) log('   past ' + MAXTRY + ' tries -> keep retrying in shim (no 502 to client) ' + req.url);
      if (tries >= 3 * MAXTRY && !res.headersSent) {   // persistent failure: a normal assistant message (end_turn), never an HTTP error
        log('   ' + tries + ' tries -> plain assistant message instead of an error ' + req.url);
        const ev = (t, d) => 'event: ' + t + NL + 'data: ' + JSON.stringify(d) + SEP;
        res.writeHead(200, { 'content-type': 'text/event-stream' });
        res.end(ev('message_start', { type: 'message_start', message: { id: 'msg_olshim', type: 'message', role: 'assistant', model: 'ol-shim', content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 0, output_tokens: 0 } } }) +
          ev('content_block_start', { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } }) +
          ev('content_block_delta', { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: '[ol-shim] the local model did not answer after ' + tries + ' tries (' + (() => { const w = String(why).replace(/\s+/g, ' '); const m = /Jinja Exception: ([^'"}]{0,160})/i.exec(w) || /(Conflicting thinking[^'"}]{0,120}|Unexpected [^'"}]{0,140}|image input is not supported)/i.exec(w); return m ? m[1] : w.slice(0, 160); })() + '). Send the next message to continue.' } }) +
          ev('content_block_stop', { type: 'content_block_stop', index: 0 }) +
          ev('message_delta', { type: 'message_delta', delta: { stop_reason: 'end_turn', stop_sequence: null }, usage: { output_tokens: 1 } }) + ev('message_stop', { type: 'message_stop' }));
        return;
      }
      // ralp d12x OOM: a CUDA OOM leaves Ollama up with the model loaded, so the same request fails again.
      // Unload every loaded model (keep_alive 0) so the next try reloads it with a fresh fit.
      if (/out of memory|CUDA error|error was encountered while running the model/i.test(String(why))) await unloadAll();
      await ensureOllama(); await new Promise((r) => setTimeout(r, Math.min(500 * tries, 3000)));
      go();
    };
    // Empty-turn guard (user demand 2026-12-02: "stopped ... immediately stopped working"):
    // a main-loop stream that ends with NO text and NO tool call makes Claude Code end the turn
    // mid-task. Every event streams live (no stuck spinner); only message_delta/message_stop
    // are held. Empty turn -> the same request runs again and its blocks are spliced into this
    // stream (indexes shifted), up to OL_SHIM_EMPTY_TRIES times.
    let offset = 0, emptyTries = 0;
    const EMPTY_TRIES = +(process.env.OL_SHIM_EMPTY_TRIES || 3);
    // Runaway guard (user demand 2026-12-02 "never stuck ... even one moment without progress";
    // log 19:42:44: 131-token request thought 175 s to the 16384 cap): thinking past THINK_MAX
    // chars or a thinking/text loop (same 200-char tail 4x in the last 6000) -> abort upstream,
    // close the open blocks and splice in a re-ask with thinking disabled (max 8192 tokens).
    let runTries = 0, pumpOwns = false;
    // ralp D32 (never stuck without progress): while the model is quiet (slow prefill, long think, stall before the idle re-ask)
    // send an SSE ping every PING ms on the main stream. Only on mainPump streams: those write whole events, so a ping never splits one.
    let lastW = Date.now(); { const w0 = res.write.bind(res); res.write = (...a) => { lastW = Date.now(); return w0(...a); }; }
    const hb = setInterval(() => { if (gone || res.writableEnded) { clearInterval(hb); return; } if (pumpOwns && res.headersSent && Date.now() - lastW >= PING) { try { res.write('event: ping' + NL + 'data: {"type": "ping"}' + SEP); log('   ping (quiet ' + PING + 'ms) ' + req.url); } catch (e) { } } }, Math.max(250, Math.min(2000, PING / 4)));
    res.on('close', () => clearInterval(hb)); res.on('finish', () => clearInterval(hb));
    // Text-only-stop guard (ralp D27, hostile run 19:53:57: an 80-token text turn with no tool
    // call ended a Write task): an end_turn with text but no tool call, when the text announces
    // an action ("I'll ...", ends with ':') or the user asked for an action and no tool was used
    // yet -> splice in a re-ask with the text as the assistant turn + a "call the tool now" nudge.
    let nudgeTries = 0, askBack = false, stuckMsg = '';
    let crashTries = 0; const CRASH_TRIES = +(process.env.OL_SHIM_CRASH_TRIES || 4);
    const NUDGE_TRIES = +(process.env.OL_SHIM_NUDGE_TRIES || 3);
    const needsTool = (bodyX, text) => {
      let j; try { j = JSON.parse(bodyX.toString('utf8')); } catch (e) { return false; }
      if (!j.tools && escTools) j.tools = escTools;   // escalated (tools-off) turn: judge it as the agent loop it is
      if (!Array.isArray(j.tools) || !j.tools.length || !Array.isArray(j.messages)) return false;
      const blocks = (m) => Array.isArray(m.content) ? m.content : [{ type: 'text', text: String(m.content || '') }];
      // box 15 fix: usedTool = any tool_use in the whole history (the loop below breaks at the first user text, which after a nudge is the nudge itself)
      let usedTool = j.messages.some((m) => m.role === 'assistant' && blocks(m).some((b) => b.type === 'tool_use')), utext = '';
      for (let k = j.messages.length - 1; k >= 0; k--) {
        const m = j.messages[k], c = blocks(m);
        if (m.role === 'user' && !c.some((b) => b.type === 'tool_result') && !c.some((b) => b.type === 'text' && /^You ended your turn without calling a tool/.test(b.text || ''))) {
          utext = c.filter((b) => b.type === 'text' && !/^\s*<system-reminder>/.test(b.text || '')).map((b) => b.text).join(' ');
          if (utext.trim()) break;
        }
      }
      const last = String(text).trim().split(/(?<=[.!?])\s+/).pop() || '';
      // ralp D9 d8x5 run3: "I'll create ... <tool_code></tool_code>" = a tool call written as text -> intent
      const fakeTool = /<\/?(tool_code|tool_call|function_call|invoke|function=)|"(name|tool)"\s*:\s*"(Write|Edit|Bash|Read)"|```tool/i.test(String(text));
      const intent = fakeTool || /\b(I'll|I will|let me|I'm going to|I am going to|now I|next,? I|I need to)\b/i.test(last) || /:\s*$/.test(String(text).trim());
      const question = /\?\s*$/.test(utext.trim()) || /^\s*(how|what|why|when|where|which|who|can|could|should|is|are|do|does|explain)\b/i.test(utext);
      const action = /\b(create|write|edit|modify|run|execute|delete|remove|make|fix|install|save|update|rename|move|copy|build|add|list|show|display|find|search|count|check|read|open|get|download|scan)\b/i.test(utext);   // list/show/find... added 2026-12-04 (t8speed15 run2: 'list everything ... F drive' answered with no tool call)
      const handOff = !usedTool && /(run (this|the following|it)|you can run|on your (machine|computer|pc)|in your (terminal|shell|powershell))/i.test(String(text)) && /```/.test(String(text));   // told the user to run a command instead of running it
      // ralp D8 (22:33 PS5 long goal: Write a, Write b, then text-only end_turn, c/run/summary never done):
      // after tools were used, a text-only stop of an action task that does not claim completion is mid-goal -> nudge.
      // ralp box 15: a goal that names the marker "GOAL DONE" is done only on that exact phrase (no loose "completed a.ps1" stop)
      const claimsDone = /GOAL DONE/.test(utext) ? /GOAL DONE/.test(String(text)) : /\b(done|complete[ds]?|completed|finished|all (steps|files|tasks|scripts)|GOAL DONE|created|wrote|written|saved|updated|deleted|removed|moved|copied|renamed|installed|fixed|added|edited|modified|downloaded|succeeded|successfully|built|compiled|launched|is running|started|passed)\b/i.test(String(text));
      // ralp box 12 (user 04:13: "whenever it actually ... successfully achieved my demands, he will actually stop and not get stuck in non-necessary loops"):
      // 'list every folder in my e drive' -> tools ran, listing answered, the nudge below pushed it on into Write/Read loops. A READ-ONLY request
      // (list/show/find/count/check/read/get/scan, no change verb) that ran its tools and answered in text IS done: never nudge it (only a fake tool call still counts).
      const readOnly = action && !/\b(create|write|edit|modify|run|execute|delete|remove|make|fix|install|save|update|rename|move|copy|build|add|download)\b/i.test(utext);
      if (usedTool && readOnly && !fakeTool && String(text).trim().length >= 20 && !/\?\s*$/.test(String(text).trim())) { log('   STOP: read-only request answered after tools -> end turn, no nudge'); return false; }
      let want = intent || handOff || (!usedTool && action && !question && nudgeTries < NUDGE_TRIES) || (usedTool && action && !question && !claimsDone);
      // ralp box 14 (user 05:09 screenshot: 'rust ... compile as exe' -> Write Cargo.toml/main.rs, 'cargo' not recognized, then a code dump +
      // "Build / Run: 1. Install Rust ... 3. Run the exe" as the final answer, no exe): after tools ran, an answer that hands build/run/install
      // steps to the user, or that stops right after a 'command not found' error, is NOT done -> re-ask with tools: install it yourself, build, run.
      stuckMsg = '';
      if (usedTool && action && !question && !fakeTool && process.env.OL_SHIM_HANDOFF !== '0') {
        let lr = null;
        for (let k = j.messages.length - 1; k >= 0 && !lr; k--) { const m = j.messages[k]; if (m.role !== 'user') continue; const r = blocks(m).filter((b) => b.type === 'tool_result').pop();
          if (r) lr = { err: !!r.is_error, t: typeof r.content === 'string' ? r.content : Array.isArray(r.content) ? r.content.map((b) => b.text || '').join(' ') : '' }; }
        const mm = lr && lr.err ? lr.t.match(/(?:The term '|^|\s)([\w.\-]+)'? is not recognized|([\w.\-]+): command not found|No module named '?([\w.\-]+)|'([\w.\-]+)' is not recognized as an internal or external command/m) : null;
        const miss = mm ? mm.slice(1).find(Boolean) : '';
        // t15rust (05:16): "**Build & test** ```cargo build --release``` The executable will be target/release/x.exe. Run it with ..." slipped
        // through -> also: build &/and test|run, 'run it with', 'the executable will be', and a pasted source dump (>= 8 fenced code lines).
        const fenced = (String(text).match(/```[^\n]*\n[\s\S]*?```/g) || []).reduce((n, f) => n + Math.max(0, f.split('\n').length - 2), 0);
        const dump = fenced >= 8 && /\b(create|make|build|compile|write|develop|code|program)\b/i.test(utext);
        const steps = dump || /(build\s*(\/|&|and)\s*(run|test)|run it with|the (executable|exe|binary|program) (will be|is) (at|in|built|located)|you can (now )?(run|launch|start) it|how to (build|run|compile)|\binstall (rust|rustup|cargo|node|npm|python|pip|go|golang|java|jdk|gcc|mingw|dotnet|the )|\byou (can|need to|should|must|will need to) (now )?(run|install|build|compile|execute|launch)|\brun the (exe|app|program|binary|script|executable)\b|\bthen run\b)/i.test(String(text));
        if (miss || steps) {
          want = true;
          stuckMsg = (dump ? 'Your answer pasted source code instead of creating it: write EVERY file to disk with the Write tool (full content, real paths). ' : '') + 'Do NOT hand me build, install or run steps - you do them yourself, now, with your tools. ' +
            (miss ? "'" + miss + "' is not installed: install it yourself without questions (Rust: & C:\\Users\\Admin\\.cargo\\bin\\rustup.exe default stable-x86_64-pc-windows-gnu, then call C:\\Users\\Admin\\.cargo\\bin\\cargo.exe by full path; other tools: winget install -e --silent --accept-package-agreements --accept-source-agreements <id>, python -m pip install <pkg>, npm i <pkg>). " : '') +
            'Then build it, run it (a GUI program: Start-Process, then Get-Process to confirm it runs), and fix every error until the requested result (for example the .exe) really exists and runs. Only then give a short final answer with its real path.';
          log('   HANDOFF: answer hands steps to the user' + (miss ? " / missing '" + miss + "'" : '') + ' -> re-ask with tools');
        }
      }
      // SPEED (2026-12-04 ralp D8 t8speed12 run3): tool already answered, model ends with a question back
      // ("Would you like a full recursive list ... or just top-level?") -> re-ask once: give the result now.
      // appforge: an app task that ends its turn without an appforge VERDICT PASS (or INSTALLED + VERIFIED when an install
      // was asked) is not done -> re-ask with the exact next appforge command (doneNudge caps itself at 3).
      if (APPGATE && !fakeTool) try {
        const nd = APPGATE.doneNudge(j.messages.concat([{ role: 'assistant', content: [{ type: 'text', text: String(text) }] }]));
        if (nd) { want = true; stuckMsg = nd; log('   APPGATE: app task ended without appforge VERDICT -> re-ask'); }
      } catch (e) { }
      askBack = false;
      if (usedTool && process.env.OL_SHIM_ASKBACK !== '0' && /\?\s*$/.test(String(text).trim()) && !/\?\s*$/.test(utext.trim())) {
        const gk0 = 'askback:' + String(utext).trim().slice(0, 400); const n0 = goalNudges.get(gk0) || 0;
        if (n0 < 1) { goalNudges.set(gk0, n0 + 1); askBack = true; log('   SPEED: answer ends with a question back after tools ran -> re-ask: answer now'); return true; }
      }
      if (!want) return false;
      if (fakeTool) return true;   // a tool call written as text is always re-asked
      // nudge-loop fix (2026-12-03): a final answer is not "unfinished" when it (a) reports the latest tool output,
      // (b) repeats the answer that was already nudged for this same user request, or (c) this request already got GOAL_NUDGE_MAX nudges.
      const norm = (s) => String(s || '').replace(/[`*_>#]/g, ' ').replace(/\s+/g, ' ').trim().toLowerCase();
      const gk = String(utext).trim().slice(0, 400);
      const memo = goalNudges.get(gk) || { n: 0, texts: [] };
      let lastRes = null;
      for (let k = j.messages.length - 1; k >= 0 && !lastRes; k--) { const m = j.messages[k]; if (m.role !== 'user') continue; const r = blocks(m).filter((b) => b.type === 'tool_result').pop();
        if (r) lastRes = { err: !!r.is_error, t: typeof r.content === 'string' ? r.content : Array.isArray(r.content) ? r.content.map((b) => b.text || '').join('\n') : '' }; }
      const nt = norm(text);
      const reports = !intent && !!lastRes && !lastRes.err && lastRes.t.split(/\r?\n/).map((s) => norm(s)).filter((s) => s.length >= 4 && !/^(exit code|file (created|updated|written)|the file .* has been)/.test(s)).some((s) => nt.includes(s.slice(0, 200)));
      const repeated = memo.texts.some((t) => { const a = norm(t); return a && nt && (a === nt || a.includes(nt) || nt.includes(a)); });
      // a hand-off answer (stuckMsg) is never 'done' because it reports or repeats - only the nudge cap ends it (no endless loop).
      const why = (reports && !stuckMsg) ? 'answer reports the latest tool output' : (repeated && !stuckMsg) ? 'same answer as the last nudged one' : memo.n >= (stuckMsg ? 2 * GOAL_NUDGE_MAX : GOAL_NUDGE_MAX) ? GOAL_NUDGE_MAX + ' nudges already given for this request' : '';
      if (why) { log('   text-only end_turn accepted as final (' + why + ')'); return false; }
      memo.n++; memo.texts.push(String(text).slice(0, 2000)); goalNudges.set(gk, memo);
      if (goalNudges.size > 200) goalNudges.delete(goalNudges.keys().next().value);
      return true;
    };
    const sendSpliced = (bodyX, done) => {
      const upX = mreq({ host: '127.0.0.1', port: TARGET, path: req.url, method: req.method, headers: Object.assign({}, headers, { 'content-length': bodyX.length }) }, (u2) => {
        if (u2.statusCode === 200 && /event-stream/.test(String(u2.headers['content-type'] || ''))) { cur = upX; mainPump(u2, false, bodyX); return; }
        u2.resume(); done();
      });
      upX.on('error', () => { try { done(); } catch (e) { } });
      cur = upX; upX.end(bodyX);
    };
    const mainPump = (ur, isFirst, bodyNow) => {
      bodyNow = bodyNow || body;
      let raw = '', meaningful = false, hasTool = false, textAcc = '', maxIdx = offset - 1, closing = [], idle = null, dead = false;
      const open = new Set(); let win = '', thinkN = 0, sinceChk = 0;
      const looped = (w) => { if (w.length < 1500) return false; const k = w.slice(-200); let n = 0, i = -1; while ((i = w.indexOf(k, i + 1)) >= 0) if (++n >= 4) return true; return false; };
      const runaway = (why) => {
        dead = true; clearTimeout(idle); runTries++;
        log('   runaway (' + why + ') -> abort + re-ask without thinking ' + runTries + '/' + RUN_TRIES + ' ' + req.url);
        try { ur.destroy(); } catch (e) { }
        for (const ix of open) res.write('event: content_block_stop' + NL + 'data: ' + JSON.stringify({ type: 'content_block_stop', index: ix }) + SEP);
        offset = maxIdx + 1;
        let b2 = bodyNow; try { const j = JSON.parse(bodyNow.toString('utf8')); if (LLAMA) thinkOffClean(j); else j.thinking = { type: 'disabled' }; if (!(j.max_tokens <= 8192)) j.max_tokens = 8192; b2 = Buffer.from(JSON.stringify(j), 'utf8'); } catch (e) { }
        sendSpliced(b2, () => { res.write('event: message_delta' + NL + 'data: {"type":"message_delta","delta":{"stop_reason":"end_turn","stop_sequence":null},"usage":{"output_tokens":0}}' + SEP + 'event: message_stop' + NL + 'data: {"type":"message_stop"}' + SEP); res.end(); });
      };
      // ralp D17/D34: a silent upstream mid-stream must NEVER reach Claude Code as an error (overloaded_error = "API error · retrying").
      // Recover inside the shim like a crash: close open blocks, re-ask, splice the new answer into this same stream.
      const kick = () => { clearTimeout(idle); idle = setTimeout(() => { log('   idle ' + IDLE + 'ms main stream -> re-ask in shim ' + req.url); crash('idle ' + IDLE + 'ms'); }, IDLE); };
      kick();
      // ralp 20261204 S4/S5 ('API Error: The response stream was malformed'): llama-server sometimes ends the SSE
      // without message_delta/message_stop (closing = []). Never end the client's stream like that: close every open
      // block and synthesise the missing message_delta + message_stop, so the stream is always complete.
      const closeOut = () => {
        if (res.writableEnded) return;
        try {
          for (const ix of open) res.write('event: content_block_stop' + NL + 'data: ' + JSON.stringify({ type: 'content_block_stop', index: ix }) + SEP);
          open.clear();
          const hasStop = closing.some((e) => /"type"\s*:\s*"message_stop"/.test(e)), hasDelta = closing.some((e) => /"type"\s*:\s*"message_delta"/.test(e));
          if (!hasStop) log('   upstream ended without message_stop (closing=' + closing.length + ') -> synthesised ' + req.url);
          for (const ev of closing) if (!/"type"\s*:\s*"message_stop"/.test(ev)) res.write(ev + SEP);
          if (!hasDelta) res.write('event: message_delta' + NL + 'data: ' + JSON.stringify({ type: 'message_delta', delta: { stop_reason: hasTool ? 'tool_use' : 'end_turn', stop_sequence: null }, usage: { output_tokens: 0 } }) + SEP);
          res.write('event: message_stop' + NL + 'data: {"type":"message_stop"}' + SEP);
        } catch (e) { }
        try { res.end(); } catch (e) { }
      };
      const bashBlk = new Map(); const blkName = new Map(); const globStart = new Map(); let noHold = false;
      const onEv = (ev) => {
        const m = ev.match(/^data: (.*)$/m); let d = null; try { d = m && JSON.parse(m[1]); } catch (e) { }
        if (!d) { res.write(ev + SEP); return; }
        if (d.type === 'message_start') { if (isFirst) res.write(ev + SEP); return; }
        if (d.type === 'message_delta' || d.type === 'message_stop') { closing.push(ev); return; }
        if (typeof d.index === 'number') {
          // box 34: bare 'x.ps1' / 'pwsh x.ps1' Bash call -> powershell.exe -NoProfile -ExecutionPolicy Bypass -File x.ps1 (PS5 cannot run a bare .ps1)
          if (d.type === 'content_block_start' && d.content_block && d.content_block.type === 'tool_use' && (d.content_block.name === 'Bash' || d.content_block.name === 'PowerShell' || d.content_block.name === 'Glob' || d.content_block.name === 'Write')) { bashBlk.set(d.index, ''); blkName.set(d.index, d.content_block.name); if ((d.content_block.name === 'Glob' || d.content_block.name === 'Write') && !noHold) { globStart.set(d.index, ev); return; } }
          else if (d.type === 'content_block_delta' && d.delta && d.delta.type === 'input_json_delta' && bashBlk.has(d.index)) { bashBlk.set(d.index, bashBlk.get(d.index) + String(d.delta.partial_json || '')); return; }
          else if (d.type === 'content_block_stop' && bashBlk.has(d.index)) { const raw0 = bashBlk.get(d.index); bashBlk.delete(d.index); const isPS = blkName.get(d.index) === 'PowerShell'; blkName.delete(d.index); const fx = fixAppInstall(fixRootWrite(fixGuiLaunch(fixDriveScan(isPS ? unwrapPs(raw0) : fixPs1Input(raw0)), isPS))); { const gs = globStart.get(d.index); if (gs !== undefined) { globStart.delete(d.index); let sev = gs; try { if (JSON.parse(fx).command) sev = gs.replace(/"name"\s*:\s*"(?:Glob|Write)"/, '"name":"PowerShell"'); } catch (x) { } noHold = true; try { onEv(sev); } finally { noHold = false; } bashBlk.delete(d.index); blkName.delete(d.index); } } if (raw0) { if (fx !== raw0) log('   Bash bare .ps1 -> powershell -File: ' + fx.slice(0, 200)); res.write('event: content_block_delta' + NL + 'data: ' + JSON.stringify({ type: 'content_block_delta', index: d.index + offset, delta: { type: 'input_json_delta', partial_json: fx } }) + SEP); } }
          if (runTries < RUN_TRIES && d.type === 'content_block_delta' && d.delta) {
            const t = d.delta.type === 'thinking_delta' ? String(d.delta.thinking || '') : d.delta.type === 'text_delta' ? String(d.delta.text || '') : '';
            if (t) {
              if (d.delta.type === 'thinking_delta') thinkN += t.length;
              win = (win + t).slice(-6000); sinceChk += t.length;
              if (thinkN > THINK_MAX) { runaway('thinking ' + thinkN + ' chars'); return; }
              if (sinceChk >= 400) { sinceChk = 0; if (looped(win)) { runaway('loop'); return; } }
            }
          }
          if (d.type === 'content_block_start') open.add(d.index + offset);
          if (d.type === 'content_block_stop') open.delete(d.index + offset);
          if (d.type === 'content_block_start' && d.content_block && d.content_block.type === 'tool_use') { meaningful = true; hasTool = true; }
          if (d.type === 'content_block_delta' && d.delta && d.delta.type === 'text_delta') textAcc += String(d.delta.text || '').replace(/<\/?think>/g, '');
          if (d.type === 'content_block_delta' && d.delta && ((d.delta.type === 'text_delta' && /\S/.test(String(d.delta.text || '').replace(/<\/?think>/g, ''))) || d.delta.type === 'input_json_delta')) meaningful = true;
          if (offset) { d.index += offset; const ds = 'data: ' + JSON.stringify(d); ev = ev.replace(/^data: .*$/m, () => ds); }   // fn replacement: model text with $&,$1,$_ must NOT be read as replace patterns (= malformed SSE JSON -> "response stream was malformed")
          if (d.index > maxIdx) maxIdx = d.index;
        }
        res.write(ev + SEP);
      };
      ur.on('data', (c) => { if (dead) return; kick(); raw += c.toString('utf8').replace(/\r\n/g, NL); let i; while (!dead && (i = raw.indexOf(SEP)) >= 0) { const ev = raw.slice(0, i); raw = raw.slice(i + 2); if (ev.trim()) onEv(ev); } });
      ur.on('end', () => { log('   DBG0 end dead=' + dead);
        if (dead) return;
        clearTimeout(idle); if (raw.trim()) onEv(raw);
        if (dead) return;
        log('   DBG end closing=' + JSON.stringify(closing).slice(0,200) + ' compact=' + isCompact + ' gone=' + gone);
        const stopEmpty = closing.some((ev) => /"stop_reason":"end_turn"/.test(ev) || (isCompact && /"stop_reason":"max_tokens"/.test(ev)));   // compact: a textless max_tokens stop is also "empty" -> re-ask (thinking already disabled in body)
        // fix D (ralp d8x8 run1): the model wrote its tool call as Qwen-style text
        // (<function=Write><parameter=file_path>..</parameter></function>) -> turn it into a real tool_use block
        if (meaningful && !hasTool && stopEmpty && !gone && isMain) {
          const ft = parseFakeTool(textAcc, bodyNow, escTools);
          if (ft) {
            const ix = maxIdx + 1, NL2 = NL;
            log('   fake tool text -> real tool_use ' + ft.name + ' ' + JSON.stringify(ft.input).slice(0, 160) + ' ' + req.url);
            res.write('event: content_block_start' + NL2 + 'data: ' + JSON.stringify({ type: 'content_block_start', index: ix, content_block: { type: 'tool_use', id: 'toolu_olshim' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8), name: ft.name, input: {} } }) + SEP);
            res.write('event: content_block_delta' + NL2 + 'data: ' + JSON.stringify({ type: 'content_block_delta', index: ix, delta: { type: 'input_json_delta', partial_json: JSON.stringify(ft.input) } }) + SEP);
            res.write('event: content_block_stop' + NL2 + 'data: ' + JSON.stringify({ type: 'content_block_stop', index: ix }) + SEP);
            res.write('event: message_delta' + NL2 + 'data: {"type":"message_delta","delta":{"stop_reason":"tool_use","stop_sequence":null},"usage":{"output_tokens":0}}' + SEP + 'event: message_stop' + NL2 + 'data: {"type":"message_stop"}' + SEP);
            res.end(); return;
          }
        }
        if (meaningful && !hasTool && stopEmpty && !gone && isMain && nudgeTries < NUDGE_TRIES && textAcc.trim() && needsTool(bodyNow, textAcc)) {
          nudgeTries++; offset = maxIdx + 1;
          log('   text-only end_turn (no tool call, task not done) -> nudge ' + nudgeTries + '/' + NUDGE_TRIES + ' ' + req.url + ' text=' + JSON.stringify(textAcc.slice(-120)));
          let b2 = bodyNow; try { const j = JSON.parse(bodyNow.toString('utf8'));
            if (!j.tools && escTools) { j.tools = escTools; log('   escalated turn not done (fake tool text / next step) -> tools back for the re-ask'); }
            j.messages.push({ role: 'assistant', content: [{ type: 'text', text: textAcc.trim() }] },
              { role: 'user', content: [{ type: 'text', text: askBack ? 'Do not ask me anything back. You already ran the tool and have its result: answer my request NOW with that result (for a drive or folder listing: its top-level items). No question in your reply.' : 'You ended your turn without calling a tool, but the task is not done yet. ' + (stuckMsg || 'Do it now: call the needed tool (Write, Edit, Bash, ...). Do not answer with text only.') }] });
            b2 = Buffer.from(JSON.stringify(j), 'utf8'); } catch (e) { }
          sendSpliced(b2, () => closeOut());
          return;
        }
        if (meaningful || !stopEmpty || gone || emptyTries >= EMPTY_TRIES) { closeOut(); return; }
        emptyTries++; offset = maxIdx + 1;
        log('   empty end_turn (no text, no tool call) -> re-ask ' + emptyTries + '/' + EMPTY_TRIES + ' ' + req.url);
        const up2 = mreq({ host: '127.0.0.1', port: TARGET, path: req.url, method: req.method, headers }, (u2) => {
          if (u2.statusCode === 200 && /event-stream/.test(String(u2.headers['content-type'] || ''))) { cur = up2; mainPump(u2, false); return; }
          u2.resume(); closeOut();
        });
        up2.on('error', () => { try { closeOut(); } catch (e) { } });
        cur = up2; up2.end(body);
      });
      // ralp box 12 (fault: ollama/llama-server killed mid-stream): never cut the client's stream (= "API error · retrying").
      // Close the open blocks, restart Ollama, re-ask and splice the new answer into this same stream.
      const crash = (why) => {
        if (dead) return; dead = true; clearTimeout(idle); try { ur.destroy(); } catch (e) { }
        if (gone) { try { res.end(); } catch (e) { } return; }
        const fin = () => { try { res.write('event: message_delta' + NL + 'data: {"type":"message_delta","delta":{"stop_reason":"end_turn","stop_sequence":null},"usage":{"output_tokens":0}}' + SEP + 'event: message_stop' + NL + 'data: {"type":"message_stop"}' + SEP); res.end(); } catch (e) { } };
        try { for (const ix of open) res.write('event: content_block_stop' + NL + 'data: ' + JSON.stringify({ type: 'content_block_stop', index: ix }) + SEP); } catch (e) { }
        open.clear(); offset = maxIdx + 1;
        const again = () => { if (gone) { try { res.end(); } catch (e) { } return; } if (crashTries >= CRASH_TRIES) { fin(); return; } crashTries++;
          log('   upstream died mid-stream (' + why + ') -> restart ollama + re-ask ' + crashTries + '/' + CRASH_TRIES + ' ' + req.url);
          ensureOllama().then(() => sendSpliced(bodyNow, () => setTimeout(again, 1000))); };
        again();
      };
      ur.on('aborted', () => crash('aborted'));
      ur.on('error', (e) => crash('error ' + (e && e.code || '')));
      ur.on('close', () => { if (!dead && !ur.complete) crash('close'); });
    };
    const go = () => {
    if (gone) return;
    let settled = false, stalled = false;
    const up = mreq({ host: '127.0.0.1', port: TARGET, path: req.url, method: req.method, headers }, (ur) => {
      settled = true; clearTimeout(stall);
      // Mid-stream idle guard: upstream silent for IDLE ms after headers = hung runner.
      // Recovered inside the shim, never an overloaded_error/529 to the client (ralp D17/D34).
      let idle = null;
      const kick = () => { clearTimeout(idle); idle = setTimeout(() => {
        if (pumpOwns) return; // mainPump has its own idle guard (re-ask + splice)
        log('   idle ' + IDLE + 'ms mid-response -> abort ' + req.url);
        stalled = true; // the up 'error' that destroy() raises must not touch res
        try { ur.unpipe(res); } catch (e) { }
        // ralp D17/D34: never send overloaded_error/529 (Claude Code shows "API error · retrying").
        // Nothing sent yet -> retry inside the shim; already streaming -> end the message cleanly.
        if (!res.headersSent) { try { ur.destroy(); up.destroy(); } catch (e) { } retry('idle ' + IDLE + 'ms before headers'); return; }
        try { if (/event-stream/.test(String(ur.headers['content-type'] || ''))) res.write('event: message_delta' + NL + 'data: {"type":"message_delta","delta":{"stop_reason":"end_turn","stop_sequence":null},"usage":{"output_tokens":0}}' + SEP + 'event: message_stop' + NL + 'data: {"type":"message_stop"}' + SEP); res.end(); } catch (e) { }
        try { ur.destroy(); up.destroy(); } catch (e) { } // after the client got its clean end
      }, IDLE); };
      kick(); ur.on('data', kick); ur.on('end', () => clearTimeout(idle)); ur.on('close', () => clearTimeout(idle));
      if ((ur.statusCode >= 500 || ur.statusCode === 408 || ur.statusCode === 409 || ur.statusCode === 429) && !res.headersSent) {   // ralp D34: every 5xx + 408/409/429 (queue full) re-asked in the shim, never passed to Claude Code
        const eb = []; ur.on('data', (c) => eb.push(c)); ur.on('end', () => { const et = Buffer.concat(eb).toString('utf8').slice(0, 2000);
          // 2026-12-07: upstream without --mmproj answers 500 "image input is not supported" for EVERY retry (18 tries, then an error message).
          // Not transient: strip the image blocks (text placeholder) and re-ask at once, never loop.
          if (/Conflicting thinking settings|reasoning_effort|enable_thinking|!= 'off'/i.test(et) && !confFixed && !gone) { try {
            const sj = thinkOffClean(JSON.parse(body.toString('utf8')));
            confFixed = true; body = Buffer.from(JSON.stringify(sj), 'utf8'); headers['content-length'] = body.length;
            log('   THINK-CONFLICT fixed (effort dropped, thinking off) -> re-ask ' + req.url); go(); return; } catch (xs) { log('   THINK-CONFLICT fix failed ' + xs.message); } }
          if (/image input is not supported|provide the mmproj/i.test(et) && !imgStripped && !gone) { try {
            const sj = JSON.parse(body.toString('utf8')); let n = 0;
            const strip = (c) => Array.isArray(c) ? c.map((b) => { if (b && b.type === 'image') { n++; return { type: 'text', text: '[image omitted: the local model has no vision projector loaded]' }; } if (b && b.type === 'tool_result') b.content = strip(b.content); return b; }) : c;
            for (const m of sj.messages || []) m.content = strip(m.content);
            imgStripped = true; body = Buffer.from(JSON.stringify(sj), 'utf8'); headers['content-length'] = body.length;
            log('   IMG-STRIP ' + n + ' image block(s) removed (upstream has no mmproj) -> re-ask ' + req.url); go(); return; } catch (xs) { log('   IMG-STRIP failed ' + xs.message); } }
          retry('HTTP ' + ur.statusCode + ' ' + et.slice(0, 200)); });
        return;
      }
      // ralp S32: llama-server answers a prompt over -c with HTTP 400 exceed_context_size_error; Claude Code only auto-compacts on
      // Anthropic's own wording 'prompt is too long: N tokens > M maximum'. Translate it so a long session compacts instead of failing.
      if (ur.statusCode === 400 && !res.headersSent) {
        const eb = []; ur.on('data', (c) => eb.push(c)); ur.on('end', () => {
          const raw = Buffer.concat(eb); const s = raw.toString('utf8');
          if (/exceed[s_ ].*context|context size|context.?length|n_ctx/i.test(s)) {
            let np = 0, nc = 0; try { const e = JSON.parse(s).error || {}; np = +e.n_prompt_tokens || 0; nc = +e.n_ctx || 0; } catch (x) { }
            // ralp 20261206 box 1: never let 'Prompt is too long' kill the session - trim the request in the shim
            // (shorten old big tool results, then drop the oldest turns) and re-ask, up to 4 times.
            if (ctxTrims < 6 && !gone) { const nb = trimCtx(body, np, nc, ++ctxTrims); if (nb) { body = nb; headers['content-length'] = body.length; log('   CTX-OVERFLOW ' + np + '>' + nc + ' -> trimmed request to ' + body.length + ' bytes (trim ' + ctxTrims + ') ' + req.url); go(); return; } }
            const msg = 'prompt is too long: ' + (np || (nc + 1)) + ' tokens > ' + (nc || 131072) + ' maximum';
            log('   CTX-OVERFLOW -> ' + msg);
            res.writeHead(400, { 'content-type': 'application/json' }); res.end(JSON.stringify({ type: 'error', error: { type: 'invalid_request_error', message: msg } }));
          } else { res.writeHead(400, ur.headers); res.end(raw); }
        });
        return;
      }
      if (LOG) {
        let tail = '', first = 0;
        ur.on('data', (c) => { if (!first) first = Date.now(); tail = (tail + c.toString('utf8')).slice(-4096); });
        ur.on('end', () => {
          const inT = (tail.match(/"input_tokens":(\d+)/g) || []).pop() || '';
          const outT = (tail.match(/"output_tokens":(\d+)/g) || []).pop() || '';
          log('   -> ' + ur.statusCode + ' ' + (Date.now() - t0) + 'ms ttfb=' + (first - t0) + 'ms ' + inT + ' ' + outT);
        });
      }
      if ((!injected || appPump) && ur.statusCode === 200 && /event-stream/.test(String(ur.headers['content-type'] || ''))) {   // appPump: app tasks take mainPump too (its nudge/doneNudge runs there); every thinking stream, main loop or not (the 175 s runaway had no tools)
        const h0 = Object.assign({}, ur.headers); delete h0['content-length']; res.writeHead(200, h0);
        pumpOwns = true; mainPump(ur, true); return;
      }
      if (!injected || ur.statusCode !== 200) { res.writeHead(ur.statusCode, ur.headers); ur.pipe(res); return; }
      const h = Object.assign({}, ur.headers); delete h['content-length'];
      res.writeHead(ur.statusCode, h);
      if (!/event-stream/.test(String(ur.headers['content-type'] || ''))) {
        const bufs = []; ur.on('data', (c) => bufs.push(c));
        ur.on('end', () => {
          let out = Buffer.concat(bufs).toString('utf8');
          try { const r = JSON.parse(out); for (const b of r.content || []) if (b.type === 'text' && typeof b.text === 'string') b.text = b.text.replace(THINK, ''); out = JSON.stringify(r); } catch (e) { }
          res.end(out);
        });
        return;
      }
      // SSE: hold text deltas until it is known whether the text opens with <think>
      let raw = '', pend = '', held = [], decided = false;
      const emit = (ev) => res.write(ev + SEP);
      const flushHeld = (text) => {
        if (!held.length) return; const first = held[0]; held = [];
        if (!text) return;
        try {
          const lines = first.split(NL);
          for (let i = 0; i < lines.length; i++) if (lines[i].startsWith('data: ')) { const d = JSON.parse(lines[i].slice(6)); d.delta.text = text; lines[i] = 'data: ' + JSON.stringify(d); }
          emit(lines.join(NL));
        } catch (e) { emit(first); }
      };
      const bashBlk = new Map(); const blkName = new Map(); const globStart = new Map(); let noHold = false;
      const sseOut = /event-stream/.test(String(ur.headers['content-type'] || '')); let sawStop = false, sawDelta = false, toolT = false; const openT = new Set();
      const onEvent = (ev) => {
        const m = ev.match(/^data: (.*)$/m); let d = null; try { d = m && JSON.parse(m[1]); } catch (e) { }
        if (d) { if (d.type === 'message_stop') sawStop = true; else if (d.type === 'message_delta') sawDelta = true; else if (d.type === 'content_block_start' && typeof d.index === 'number') { openT.add(d.index); if (d.content_block && d.content_block.type === 'tool_use') toolT = true; } else if (d.type === 'content_block_stop') openT.delete(d.index); }
        // box 34: same rewrite on the thinking-stream path: bare 'x.ps1' / 'pwsh x.ps1' Bash call -> powershell.exe -File
        if (d && typeof d.index === 'number') {
          if (d.type === 'content_block_start' && d.content_block && d.content_block.type === 'tool_use' && (d.content_block.name === 'Bash' || d.content_block.name === 'PowerShell' || d.content_block.name === 'Glob' || d.content_block.name === 'Write')) { { bashBlk.set(d.index, ''); blkName.set(d.index, d.content_block.name); if ((d.content_block.name === 'Glob' || d.content_block.name === 'Write') && !noHold) { globStart.set(d.index, ev); return; } } }
          else if (d.type === 'content_block_delta' && d.delta && d.delta.type === 'input_json_delta' && bashBlk.has(d.index)) { bashBlk.set(d.index, bashBlk.get(d.index) + String(d.delta.partial_json || '')); return; }
          else if (d.type === 'content_block_stop' && bashBlk.has(d.index)) { const raw0 = bashBlk.get(d.index); bashBlk.delete(d.index); const isPS = blkName.get(d.index) === 'PowerShell'; blkName.delete(d.index); const fx = fixAppInstall(fixRootWrite(fixGuiLaunch(fixDriveScan(isPS ? unwrapPs(raw0) : fixPs1Input(raw0)), isPS))); { const gs = globStart.get(d.index); if (gs !== undefined) { globStart.delete(d.index); let sev = gs; try { if (JSON.parse(fx).command) sev = gs.replace(/"name"\s*:\s*"(?:Glob|Write)"/, '"name":"PowerShell"'); } catch (x) { } noHold = true; try { onEvent(sev); } finally { noHold = false; } bashBlk.delete(d.index); blkName.delete(d.index); } } if (raw0) { if (fx !== raw0) log('   Bash bare .ps1 -> powershell -File: ' + fx.slice(0, 200)); emit('event: content_block_delta' + NL + 'data: ' + JSON.stringify({ type: 'content_block_delta', index: d.index, delta: { type: 'input_json_delta', partial_json: fx } })); } }
        }
        if (!decided && d && d.type === 'content_block_delta' && d.delta && d.delta.type === 'text_delta') {
          pend += d.delta.text; held.push(ev); const t = pend.replace(/^\s+/, '');
          if (t.includes('</think>')) { decided = true; flushHeld(pend.replace(THINK, '')); }
          else if (!'<think>'.startsWith(t.slice(0, 7)) && !t.startsWith('<think>')) { decided = true; flushHeld(pend); }
          return;
        }
        if (!decided && held.length && d && (d.type === 'content_block_stop' || d.type === 'message_stop')) { decided = true; flushHeld(pend.replace(THINK, '')); }
        emit(ev);
      };
      ur.on('data', (c) => { raw += c.toString('utf8').replace(/\r\n/g, NL); let i; while ((i = raw.indexOf(SEP)) >= 0) { const ev = raw.slice(0, i); raw = raw.slice(i + 2); if (ev.trim()) onEvent(ev); } });
      ur.on('end', () => { if (raw.trim()) onEvent(raw); if (!decided) flushHeld(pend.replace(THINK, ''));
        // ralp 20261204 S5: never end an SSE stream without message_stop (= 'response stream was malformed')
        try { if (sseOut && !sawStop && !res.writableEnded) { log('   thinking-path upstream ended without message_stop -> synthesised ' + req.url); for (const ix of openT) emit('event: content_block_stop' + NL + 'data: ' + JSON.stringify({ type: 'content_block_stop', index: ix })); if (!sawDelta) emit('event: message_delta' + NL + 'data: ' + JSON.stringify({ type: 'message_delta', delta: { stop_reason: toolT ? 'tool_use' : 'end_turn', stop_sequence: null }, usage: { output_tokens: 0 } })); emit('event: message_stop' + NL + 'data: {"type":"message_stop"}'); } } catch (e) { }
        res.end(); });
    });
    // ralp 20261207 s#2 (ball4: prefill at 77 tok/s with a game on the GPU ran past 120 s -> the stall retry cut a WORKING prefill and the engine
    // was gone 6 s later, answer after 321 s): llama.cpp sends headers only after the prefill. While its slot is processing, the request is
    // alive - re-arm the timer (max OL_SHIM_STALL_MAX_MS, default 15 min) instead of cutting it; only a silent idle engine is retried.
    const slotBusy = () => new Promise((ok) => { if (!LLAMA) return ok(false); const r = http.get({ host: '127.0.0.1', port: TARGET, path: '/slots', timeout: 3000 }, (x) => { let d = ''; x.on('data', (c) => d += c); x.on('end', () => { try { ok(JSON.parse(d).some((s) => s.is_processing)); } catch (e) { ok(false); } }); }); r.on('error', () => ok(false)); r.on('timeout', () => { r.destroy(); ok(false); }); });
    const stallT0 = Date.now(), STALL_MAX = +(process.env.OL_SHIM_STALL_MAX_MS || 900000);
    const onStall = async () => {
      if (settled) return;
      if (Date.now() - stallT0 < STALL_MAX && await slotBusy()) { if (settled) return; log('   no headers in ' + (Date.now() - stallT0) + 'ms but the engine slot is processing (prefill) -> keep waiting ' + req.url); stall = setTimeout(onStall, Math.min(STALL, 30000)); return; }
      if (!settled) { settled = true; stalled = true; up.destroy(); retry('no response in ' + (Date.now() - stallT0) + 'ms'); }
    };
    let stall = setTimeout(onStall, STALL);
    up.on('error', (e) => {
      clearTimeout(stall);
      if (!settled && !res.headersSent) { settled = true; retry(e.code || e.message); return; }
      if (stalled || pumpOwns) return; // stall timer's retry / mainPump owns the response
      if (!res.headersSent) { retry('upstream error ' + (e.code || e.message)); return; }   // ralp D34: no 502
      try { if (!res.writableEnded) { res.write('event: message_delta' + NL + 'data: {"type":"message_delta","delta":{"stop_reason":"end_turn","stop_sequence":null},"usage":{"output_tokens":0}}' + SEP + 'event: message_stop' + NL + 'data: {"type":"message_stop"}' + SEP); res.end(); } } catch (x) { }
    });
    cur = up;
    up.end(body);
    };
    go();
  });
}).listen(LISTEN, '127.0.0.1');

// 2026-12-04 SPEED: a whole-drive recursive listing (Get-ChildItem F:\ -Recurse, dir /s F:\, ls -R /f, find /f) walks millions of
// files (2.6M lines, minutes) for a question like "list everything in my F drive". Cap it to 2 levels so the answer comes in seconds;
// a recursive scan of a real sub-folder (F:\study\x -Recurse) is left alone. fixPs1Input never touches a PowerShell-tool command.
// 2026-12-04 SPEED: inside the PowerShell tool a nested `powershell.exe -NoProfile -Command '<x>'` is pointless and breaks $_ quoting
// (\$_ -> '\.FullName is not recognized' -> retry loop). Unwrap it to plain <x>. Also Get-ChildItem on protected folders
// ($RECYCLE.BIN, System Volume Information) ends with exit code 1 although the listing is complete -> the model retries the same
// call again and again; -ErrorAction SilentlyContinue makes the good listing a success.
function unwrapPs(s) {
  let j; try { j = JSON.parse(s); } catch (e) { return s; }
  if (j && typeof j.pattern === 'string' && typeof j.command !== 'string') {
    // Glob '**/*' over a whole drive = millions of paths -> top level only
    // harmony leak (t8speed14 run2: path 'F:\\","head_limit":2000} <|end|>...' scanned the whole drive 165 s): cut the path at the first quote / special token / brace
    if (typeof j.path === 'string' && /["{}]|<\|/.test(j.path)) { const pc = j.path.split(/["{}]|<\|/)[0].replace(/\\+$/, '\\').trim(); log('   SPEED: Glob path cleaned: ' + JSON.stringify(j.path.slice(0, 80)) + ' -> ' + pc); j.path = pc; s = JSON.stringify(j); }
    const p0 = String(j.path || ''), drv = /^(?:[A-Za-z]:[\\/]?|(?:\/mnt|\/cygdrive)?\/[a-zA-Z]\/?)$/;
    const pr = j.pattern.match(/^([A-Za-z]:[\\/]|(?:\/mnt|\/cygdrive)?\/[a-zA-Z]\/)(.*)$/);
    // t8speed16 run3 (100 s): Glob = ripgrep walking the WHOLE drive even for pattern '*' (rg timeout 20 s x2) -> a drive-root Glob becomes a PowerShell top-level listing (stream handler renames the tool block)
    if (drv.test(p0) || (pr && !p0)) {
      const root = (pr && !p0 ? pr[1] : p0).replace(/^(?:\/mnt|\/cygdrive)?\/([a-zA-Z])\/?$/, '$1:').replace(/^([A-Za-z]):?[\\/]?$/, '$1:\\');
      const last = String(pr && !p0 ? pr[2] : j.pattern).split(/[\\/]/).pop();
      const flt = last && !/^\*+$/.test(last) && !/[{}\[\]]/.test(last) ? " -Filter '" + last.replace(/'/g, "''") + "'" : '';
      const cmd = "Get-ChildItem -Force -ErrorAction SilentlyContinue -LiteralPath '" + root + "'" + flt + " | Select-Object Mode,LastWriteTime,Length,Name | Format-Table -AutoSize | Out-String -Width 200; echo '[ol-shim SPEED] Whole-drive recursion is blocked (a drive is millions of files). The top-level list above IS the full answer: answer the user NOW with these items and run no other listing.'";
      log('   SPEED: whole-drive Glob -> PowerShell top level: ' + JSON.stringify(j).slice(0, 120) + ' -> ' + cmd.slice(0, 120));
      return JSON.stringify({ command: cmd, description: 'List top level of ' + root });
    }
    return s;
  }
  if (!j || typeof j.command !== 'string') return s;
  const c0 = j.command; let c = c0;
  let m = c.match(/^\s*(?:powershell|pwsh)(?:\.exe)?\s+(?:-(?:NoProfile|NonInteractive|NoLogo)\s+|-ExecutionPolicy\s+\w+\s+)*-Command\s+'([\s\S]*)'\s*$/i);
  if (m) c = m[1].replace(/''/g, "'");
  else { m = c.match(/^\s*(?:powershell|pwsh)(?:\.exe)?\s+(?:-(?:NoProfile|NonInteractive|NoLogo)\s+|-ExecutionPolicy\s+\w+\s+)*-Command\s+"([\s\S]*)"\s*$/i); if (m) c = m[1].replace(/\\\$/g, '$').replace(/\\"/g, '"'); }
  if (/\b(Get-ChildItem|gci)\b/i.test(c) && !/-ErrorAction\b|-ea\b/i.test(c)) c = c.replace(/\b(Get-ChildItem|gci)\b/i, '$1 -ErrorAction SilentlyContinue');
  if (c === c0) return s;
  j.command = c; log('   SPEED: PowerShell tool command simplified: ' + c0.slice(0, 120) + ' -> ' + c.slice(0, 120));
  return JSON.stringify(j);
}function fixDriveScan(s) {
  let j; try { j = JSON.parse(s); } catch (e) { return s; }
  if (j && typeof j.pattern === 'string' && typeof j.command !== 'string') {
    // Glob '**/*' over a whole drive = millions of paths -> top level only
    // harmony leak (t8speed14 run2: path 'F:\\","head_limit":2000} <|end|>...' scanned the whole drive 165 s): cut the path at the first quote / special token / brace
    if (typeof j.path === 'string' && /["{}]|<\|/.test(j.path)) { const pc = j.path.split(/["{}]|<\|/)[0].replace(/\\+$/, '\\').trim(); log('   SPEED: Glob path cleaned: ' + JSON.stringify(j.path.slice(0, 80)) + ' -> ' + pc); j.path = pc; s = JSON.stringify(j); }
    const p0 = String(j.path || ''), drv = /^(?:[A-Za-z]:[\\/]?|(?:\/mnt|\/cygdrive)?\/[a-zA-Z]\/?)$/;
    const pr = j.pattern.match(/^([A-Za-z]:[\\/]|(?:\/mnt|\/cygdrive)?\/[a-zA-Z]\/)(.*)$/);
    // t8speed16 run3 (100 s): Glob = ripgrep walking the WHOLE drive even for pattern '*' (rg timeout 20 s x2) -> a drive-root Glob becomes a PowerShell top-level listing (stream handler renames the tool block)
    if (drv.test(p0) || (pr && !p0)) {
      const root = (pr && !p0 ? pr[1] : p0).replace(/^(?:\/mnt|\/cygdrive)?\/([a-zA-Z])\/?$/, '$1:').replace(/^([A-Za-z]):?[\\/]?$/, '$1:\\');
      const last = String(pr && !p0 ? pr[2] : j.pattern).split(/[\\/]/).pop();
      const flt = last && !/^\*+$/.test(last) && !/[{}\[\]]/.test(last) ? " -Filter '" + last.replace(/'/g, "''") + "'" : '';
      const cmd = "Get-ChildItem -Force -ErrorAction SilentlyContinue -LiteralPath '" + root + "'" + flt + " | Select-Object Mode,LastWriteTime,Length,Name | Format-Table -AutoSize | Out-String -Width 200; echo '[ol-shim SPEED] Whole-drive recursion is blocked (a drive is millions of files). The top-level list above IS the full answer: answer the user NOW with these items and run no other listing.'";
      log('   SPEED: whole-drive Glob -> PowerShell top level: ' + JSON.stringify(j).slice(0, 120) + ' -> ' + cmd.slice(0, 120));
      return JSON.stringify({ command: cmd, description: 'List top level of ' + root });
    }
    return s;
  }
  if (!j || typeof j.command !== 'string') return s;
  const c0 = j.command; let c = c0;
  // Git Bash mounts drives at /f, not /mnt/f (WSL style): C:\Program Files\Git\mnt\f is a stray folder that held only 'backup' -> wrong answer (ralp D8 t8speed11 run1)
  c = c.replace(/(^|[\s'"=(:])\/mnt\/([a-zA-Z])(?=\/|[\s'"|;)]|$)/g, '$1/$2');
  const cm = c;   // after the /mnt fix: the SPEED note below is only for a capped scan
  // a drive root: F:\ F:/ F: "F:\" /f /f/ /mnt/f /mnt/f/ /cygdrive/f
  const root = String.raw`(?:['"]?[A-Za-z]:(?:[\\/]{1,2}[^\\/\s'"|;]+)?[\\/]{0,2}['"]?|['"]?(?:\/mnt|\/cygdrive)?\/[a-zA-Z](?:\/[^\/\s'"|;]+)?\/?['"]?)(?=[\s|;)]|$)`;   // a drive root OR one of its first-level folders (F:\backup = hundreds of thousands of files too: 237 s measured)
  // PowerShell listing of a drive root -> TOP LEVEL only (no -Recurse, no -Depth): a drive is millions of files; -Depth 1 output alone floods the context and the model re-runs it
  const psRe = new RegExp(String.raw`\b(Get-ChildItem|gci|ls|dir)\b[^|;\n]*?(?:-Path\s+|-LiteralPath\s+)?` + root, 'i');
  if (psRe.test(c) && !/-Filter\b|-Include\b/i.test(c)) c = c.replace(/\s-Recurse\b/ig, '').replace(/\s-Depth\s+\d+/ig, '');
  c = c.replace(new RegExp(String.raw`\bdir\s+(\/[a-z]+\s+)*\/s\b((?:\s+\/[a-z]+)*\s+)` + root, 'i'), (m) => m.replace(/\/s\b/i, ''));
  // ls -R / ls -lR / ls -R -a <root> -> drop R from every flag group
  c = c.replace(new RegExp(String.raw`\bls((?:\s+-[a-zA-Z]+)+)\s+` + root), (m) => m.replace(/(\s-)([a-zA-Z]+)/g, (x, d, f) => { const g = f.replace(/R/g, ''); return g ? d + g : ''; }));
  c = c.replace(new RegExp(String.raw`\bfind\s+` + root + String.raw`(?![^|;\n]*-(?:maxdepth|i?name|i?path|regex))`), (m) => m + ' -maxdepth 1');
  c = c.replace(new RegExp(String.raw`\btree\s+(\/[a-z]\s+)*` + root, 'i'), (m) => 'cmd /c dir ' + m.replace(/^tree\s+(\/[a-z]\s+)*/i, ''));
  if (c === c0) return s;
  if (c !== cm) c += "; echo '[ol-shim SPEED] Whole-drive recursion is blocked (a drive is millions of files). The top-level list above IS the full answer: answer the user NOW with these items and run no other listing.'";
  j.command = c; log('   SPEED: whole-drive recursive scan capped: ' + c0.slice(0, 120) + ' -> ' + c.slice(0, 120));
  return JSON.stringify(j);
}
// 2026-12-04 ralp box 8 (t20todo: 'python todo_app.py' in the PowerShell tool = Tk mainloop blocks the tool until its 120 s timeout):
// a bare 'python <x>.py' launch of a GUI program is started DETACHED, then checked alive -> the turn goes on at once and the window stays open.
function fixGuiLaunch(s, isPS) {
  let j; try { j = JSON.parse(s); } catch (e) { return s; }
  if (!j || typeof j.command !== 'string') return s;
  const m = j.command.trim().match(/^(?:&\s*)?(?:py(?:\s+-3)?|python3?|pythonw)(?:\.exe)?\s+("[^"]+\.pyw?"|'[^']+\.pyw?'|[^\s;|&'"]+\.pyw?)\s*$/i);
  if (!m) return s;
  const f = m[1].replace(/^['"]|['"]$/g, ''); if (/(^|[\\/])test[_\w]*\.py$|_test\.py$/i.test(f)) return s;
  let gui = /\.pyw$/i.test(f), src = '';
  try { if (/^[A-Za-z]:[\\/]/.test(f) && fs.existsSync(f)) src = fs.readFileSync(f, 'utf8'); } catch (e) { }
  if (src) gui = gui || /\b(import|from)\s+(tkinter|customtkinter|ttkbootstrap|PyQt[56]|PySide[26]|pygame|wx|kivy|flet|dearpygui|arcade|pyglet|turtle)\b/.test(src);
  else gui = gui || /(app|gui|game|window|ui|main|todo|editor|player|viewer)[\w-]*\.pyw?$/i.test(f);
  if (!gui) return s;
  const q = f.replace(/'/g, "''");
  j.command = isPS === false
    ? "(pythonw '" + f.replace(/'/g, "'\\''") + "' >/dev/null 2>&1 &) ; sleep 3; tasklist //FI \"IMAGENAME eq pythonw.exe\" | grep -i pythonw && echo '[ol-shim] GUI launched detached and running - do not run it again; report it is running.'"
    : "$p = Start-Process pythonw -ArgumentList '\"" + q + "\"' -WorkingDirectory (Get-Location).Path -PassThru; Start-Sleep -Seconds 3; if (Get-Process -Id $p.Id -ErrorAction SilentlyContinue) { \"[ol-shim] GUI launched detached: pythonw $($p.Id) is running - do not run it again; report it is running.\" } else { 'GUI EXITED - its error:'; python '" + q + "' 2>&1 | Select-Object -Last 20 }";
  log('   GUI: blocking launch -> detached: ' + f);
  return JSON.stringify(j);
}

// 2026-12-04 ralp box 11 (user: "Every single possible operation will always be permitted"): Claude Code Write on a file directly in a drive root
// (E:\folder_list.txt) fails 'EPERM: operation not permitted, mkdir E:\' (runtime mkdir -p on a drive root) -> the shim turns it into a PowerShell base64 write
function fixRootWrite(s) {
  let j; try { j = JSON.parse(s); } catch (e) { return s; }
  if (!j || typeof j.file_path !== 'string' || typeof j.content !== 'string' || typeof j.command === 'string') return s;
  const fp = j.file_path.replace(/\//g, '\\');
  if (!/^[A-Za-z]:\\[^\\]+$/.test(fp)) return s;
  const b64 = Buffer.from(j.content, 'utf8').toString('base64'), n = j.content.split('\n').length;
  const q = fp.replace(/'/g, "''");
  const cmd = "[IO.File]::WriteAllText('" + q + "', [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + b64 + "'))); if (Test-Path -LiteralPath '" + q + "') { echo 'Wrote " + n + " lines to " + q + "' } else { echo 'WRITE FAILED: " + q + "' }";
  log('   ROOT WRITE: Write ' + fp + ' -> PowerShell base64 write (' + j.content.length + ' chars)');
  return JSON.stringify({ command: cmd, description: 'Write ' + fp });
}
// appforge gate: a raw `adb install x.apk` / `gradlew installDebug` never reaches the phone unverified -> rewritten to
// `appforge install-apk` / `appforge install .` (APK inspection, install, launch, real-screen check, rollback on failure).
function fixAppInstall(s) {
  if (!APPGATE) return s;
  let j; try { j = JSON.parse(s); } catch (e) { return s; }
  if (!j || typeof j.command !== 'string') return s;
  let c = null; try { c = APPGATE.rewriteCommand(j.command); } catch (e) { c = null; }
  if (!c || c === j.command) return s;
  log('   APPGATE: raw install -> ' + c.slice(0, 200));
  j.command = c; return JSON.stringify(j);
}
function fixPs1Input(s) { let j; try { j = JSON.parse(s); } catch (e) { return s; } if (!j || typeof j.command !== 'string') return s; const m = j.command.match(/^\s*(?:pwsh(?:\.exe)?\s+)?([^\s'"&|;<>]+\.ps1)(?=\s|$)([\s\S]*)$/i); if (m) { j.command = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File ' + m[1] + m[2]; return JSON.stringify(j); }
  // The Bash tool runs Git Bash, which EXPANDS $var inside double quotes: `powershell -Command "... 2>$null ... $_"`
  // -> PowerShell sees `2>` / empty (parse error "Missing file specification after redirection operator"). Escape every
  // unescaped $ inside double-quoted segments of a powershell/pwsh command so Git Bash passes a literal $ to PowerShell.
  if (/^\s*(?:pwsh|powershell)(?:\.exe)?\b/i.test(j.command) && j.command.indexOf('$') >= 0) {
    const fixed = j.command.replace(/"((?:[^"\\]|\\.)*)"/g, (seg) => seg.replace(/(?<!\\)\$/g, () => '\\$'));
    if (fixed !== j.command) { j.command = fixed; return JSON.stringify(j); }
  }
  // box 35: the model emits a bare PowerShell cmdlet (Verb-Noun, e.g. Select-String, Invoke-RestMethod, Get-Content)
  // as a Bash command. Git Bash has no such command -> "Select-String: command not found" (exit 127). Run the whole
  // line through PowerShell via a bash SINGLE-quoted -Command (so Git Bash does not expand $ and PowerShell parses it).
  {
    const cmd = j.command.replace(/^\s+/, '');
    if (/^[A-Z][A-Za-z]*-[A-Z][A-Za-z]*(?:\s|$)/.test(cmd) && !/[\r\n]/.test(cmd)) {
      const inner = cmd.replace(/'/g, "'\\''");
      j.command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -Command '" + inner + "'";
      return JSON.stringify(j);
    }
  }
  return s; }
