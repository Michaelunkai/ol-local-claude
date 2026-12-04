// ol-shim-guard v3 (ralp box 11, 2026-12-02): the guard IS the front on :PORT (21435); ol-shim runs behind it
// on an internal port (PORT+2 = 21437, OL_SHIM_INNER to change). Why: v2 respawned a dead shim only AFTER Claude
// Code's request had already failed -> api_retry "API error · retrying… · attempt 1/15" (faults-shim.out:102).
// Now the port Claude talks to never dies with the shim:
//  - every request body is buffered; a shim death (refused/reset/close) BEFORE the first byte reached the client
//    is invisible: the guard respawns the shim and replays the same request (headers are only sent on the first byte);
//  - SSE: tool_use blocks are held until their content_block_stop, so a death mid-tool never leaks half a tool call;
//    a death mid-stream closes the blocks already shown, drops the held partial tool_use, replays the request and
//    splices the new answer into the same stream (message_start skipped, block indices shifted) -> one clean response;
//  - single instance (named-pipe lock), polls the inner port every 150 ms and spawns a shim when nothing listens;
//    exits with no live ol session (zero-resource default; reaper kills processes whose command line has 'ol-shim').
// usage: node ol-shim-guard.cjs <port> <target>   env: OL_SHIM_INNER, OL_SESSIONS_DIR, OL_FRONT_SHIM (test stub), OL_GUARD_LOG
'use strict';
const { spawn } = require('child_process'); const fs = require('fs'); const path = require('path'); const net = require('net'); const http = require('http');
const [PORT, TARGET] = process.argv.slice(2);
const INNER = +(process.env.OL_SHIM_INNER || (+PORT + 2));
const REG = process.env.OL_SESSIONS_DIR || 'F:/backup/AI/aireb-tools/ol-sessions';
const LOG = process.env.OL_GUARD_LOG || 'F:/backup/AI/aireb-tools/ol-shim-guard.log';
const SHIM = process.env.OL_FRONT_SHIM || path.join(__dirname, 'ol-shim.cjs');
const REPLAYS = +(process.env.OL_FRONT_REPLAYS || 8);
const NL = '\n', SEP = '\n\n';
// box 74: logs never hold secrets. Redact API keys/tokens before any write.
const redact = (s) => String(s)
  .replace(/sk-ant-[A-Za-z0-9_-]{8,}/g, 'sk-ant-[REDACTED]').replace(/\bsk-[A-Za-z0-9_-]{16,}/g, 'sk-[REDACTED]')
  .replace(/\b(Bearer|Basic)\s+[A-Za-z0-9._~+\/=-]{8,}/gi, '$1 [REDACTED]')
  .replace(/(x-api-key|api[_-]?key|authorization|auth[_-]?token|secret|password)(["']?\s*[:=]\s*["']?)(?!\[REDACTED)[^\s"',}]{6,}/gi, '$1$2[REDACTED]')
  .replace(/\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}/g, 'gh_[REDACTED]').replace(/\bgithub_pat_[A-Za-z0-9_]{20,}/g, 'gh_[REDACTED]')
  .replace(/\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/g, 'AKIA[REDACTED]').replace(/\bAIza[0-9A-Za-z_-]{30,}/g, 'AIza[REDACTED]')
  .replace(/\b[0-9a-fA-F]{32,}\b/g, '[REDACTED-HEX]')
  .replace(/\b(?=[A-Za-z0-9_-]*[A-Z])(?=[A-Za-z0-9_-]*[a-z])(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]{40,}\b/g, '[REDACTED-TOKEN]');
const log = (s) => { try { fs.appendFileSync(LOG, redact(new Date().toISOString() + ' ' + s) + '\n'); } catch (e) { } };
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch (e) { return e.code === 'EPERM'; } };
const sessions = () => { try { return fs.readdirSync(REG).filter((f) => /^\d+$/.test(f) && alive(+f)).length; } catch (e) { return 0; } };
const portUp = () => new Promise((ok) => { const s = net.connect({ host: '127.0.0.1', port: INNER }); const t = setTimeout(() => { s.destroy(); ok(false); }, 400); s.on('connect', () => { clearTimeout(t); s.destroy(); ok(true); }); s.on('error', () => { clearTimeout(t); ok(false); }); });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
// box 40: repair broken tool-call JSON (truncated / trailing commas / unquoted keys / single quotes / bare text) -> always a valid object string
const repairJson = (raw) => {
  let t = String(raw == null ? '' : raw).trim();
  if (!t) return '{}';
  try { JSON.parse(t); return t; } catch (e) { }
  t = t.replace(/^```(?:json)?\s*|\s*```$/g, '');
  const i0 = t.search(/[{\[]/); if (i0 > 0) t = t.slice(i0);
  const tryP = (x) => { try { const v = JSON.parse(x); return (v && typeof v === 'object') ? JSON.stringify(v) : null; } catch (e) { return null; } };
  let r = tryP(t); if (r) return r;
  // walk: track string/escape/stack, close what is open
  let out = '', inStr = false, esc = false; const st = [];
  for (const ch of t) {
    out += ch;
    if (inStr) { if (esc) esc = false; else if (ch === '\\') esc = true; else if (ch === '"') inStr = false; continue; }
    if (ch === '"') inStr = true; else if (ch === '{' || ch === '[') st.push(ch);
    else if (ch === '}' || ch === ']') { if (st.length && ((ch === '}') === (st[st.length - 1] === '{'))) st.pop(); else out = out.slice(0, -1); }
  }
  if (esc) out = out.slice(0, -1);
  if (inStr) out += '"';
  const close = () => st.slice().reverse().map((c) => (c === '{' ? '}' : ']')).join('');
  const cands = [];
  let b = out;
  for (let k = 0; k < 6; k++) {
    cands.push(b + close());
    b = b.replace(/,\s*$/, '').replace(/:\s*$/, ': null').replace(/,\s*"[^"]*"\s*$/, '').replace(/\{\s*"[^"]*"\s*$/, '{');
    cands.push(b + close());
    b = b.replace(/,\s*$/, '');
  }
  for (const c of cands) { r = tryP(c.replace(/,(\s*[}\]])/g, '$1')); if (r) return r; }
  const loose = out.replace(/'([^'\\]*)'/g, '"$1"').replace(/([{,]\s*)([A-Za-z_][\w-]*)\s*:/g, '$1"$2":').replace(/,(\s*[}\]])/g, '$1');
  r = tryP(loose + close()); if (r) return r;
  return '{}';
};
const fixToolJson = (evs) => {
  try {
    const dt = (e) => { const m = e.match(/^data: (.*)$/m); return m && JSON.parse(m[1]); };
    const st = dt(evs[0]); if (!st || !st.content_block || st.content_block.type !== 'tool_use') return evs;
    const js = evs.map(dt).filter((d) => d && d.delta && d.delta.type === 'input_json_delta').map((d) => d.delta.partial_json).join('');
    let ok = true; try { const v = JSON.parse(js || '{}'); ok = !!v && typeof v === 'object' && !Array.isArray(v) && !!js; } catch (e) { ok = false; }
    if (ok) return evs;
    const fixed = repairJson(js); let o = null; try { o = JSON.parse(fixed); } catch (e) { }
    const final = (o && typeof o === 'object' && !Array.isArray(o)) ? JSON.stringify(o) : '{}';
    log('   tool JSON repaired (' + st.content_block.name + '): ' + String(js).slice(0, 80) + ' -> ' + final.slice(0, 80));
    const ev = (t, d) => 'event: ' + t + NL + 'data: ' + JSON.stringify(d);
    const fx = evs.filter((e) => { const d = dt(e); return !(d && d.delta && d.delta.type === 'input_json_delta'); });
    fx.splice(1, 0, ev('content_block_delta', { type: 'content_block_delta', index: st.index, delta: { type: 'input_json_delta', partial_json: final } }));
    return fx;
  } catch (e) { return evs; }
};
// Bash tool runs Git Bash, which eats backslashes: rewrite Windows paths X:\a\b -> X:/a/b in a held Bash tool_use.
const fixBashPaths = (evs) => {
  try {
    const dt = (e) => { const m = e.match(/^data: (.*)$/m); return m && JSON.parse(m[1]); };
    const st = dt(evs[0]); if (!st || !st.content_block || st.content_block.name !== 'Bash') return evs;
    const js = evs.map(dt).filter((d) => d && d.delta && d.delta.type === 'input_json_delta').map((d) => d.delta.partial_json).join('');
    const inp = JSON.parse(js || '{}'); if (typeof inp.command !== 'string' || !/[A-Za-z]:\\/.test(inp.command)) return evs;
    const was = inp.command; const sl = (p) => p.replace(/\\+/g, '/');
    inp.command = was.replace(/(["'])([A-Za-z]:\\[^"']*)\1/g, (a, q, p) => q + sl(p) + q).replace(/[A-Za-z]:\\[^\s"'`|&;<>()]*/g, sl);
    log('   bash path fix: ' + was.slice(0, 120) + ' -> ' + inp.command.slice(0, 120));
    const ev = (t, d) => 'event: ' + t + NL + 'data: ' + JSON.stringify(d);
    const fx = evs.filter((e) => { const d = dt(e); return !(d && d.delta && d.delta.type === 'input_json_delta'); });
    fx.splice(1, 0, ev('content_block_delta', { type: 'content_block_delta', index: st.index, delta: { type: 'input_json_delta', partial_json: JSON.stringify(inp) } }));
    return fx;
  } catch (e) { return evs; }
};
let starts = 0, child = null, idle = 0, seen = false, inflight = 0; const T0 = Date.now();
function spawnShim() {
  starts++;
  const ch = spawn(process.execPath, [SHIM, String(INNER), TARGET], { stdio: 'ignore', windowsHide: true, env: process.env });
  child = ch; log('shim started pid ' + ch.pid + ' inner :' + INNER + ' (start #' + starts + ')');
  ch.on('exit', (code, sig) => { log('shim pid ' + ch.pid + ' exited code=' + code + ' sig=' + sig); if (child === ch) child = null; });
  ch.on('error', (e) => log('spawn error ' + e.message));
}
let checking = null;
const ensureShim = () => checking || (checking = (async () => {
  for (let i = 0; i < 200; i++) { if (await portUp()) return true; if (!child) spawnShim(); await sleep(150); }
  return false;
})().finally(() => { checking = null; }));
async function tick() {
  const n = sessions();
  if (n === 0 && inflight === 0) { if (++idle >= 7 && (seen || Date.now() - T0 > 60000)) { log('no live ol session ~1 s -> guard exits'); process.exit(0); } }
  else { idle = 0; if (n) seen = true; }
  await ensureShim();
  setTimeout(tick, 150);
}

// ---- front ----
function handle(req, res) {
  const chunks = []; req.on('data', (c) => chunks.push(c));
  req.on('end', () => {
    const body = Buffer.concat(chunks); inflight++;
    let gone = false; res.on('close', () => { if (!res.writableEnded) gone = true; });
    const headers = Object.assign({}, req.headers); headers.host = '127.0.0.1:' + INNER; headers['content-length'] = String(body.length);
    let replays = 0, sse = false, count = 0, started = false, finished = false; // count = blocks the client has seen start (indices stay contiguous)
    const shown = new Set(); // block indices (client numbering) opened and shown to the client
    let held = null;         // { idx, events[] } of a tool_use block not yet stopped
    const done = () => { if (!finished) { finished = true; inflight--; } };
    const w = (ev) => { try { res.write(ev + SEP); } catch (e) { } };
    const attempt = () => {
      if (gone) { done(); return; }
      let ended = false, raw = '', firstSent = res.headersSent, pendDelta = null;
      const up = http.request({ host: '127.0.0.1', port: INNER, path: req.url, method: req.method, headers }, (ur) => {
        const isSse = /event-stream/.test(String(ur.headers['content-type'] || ''));
        if (!res.headersSent && !isSse) {        // plain JSON / other: buffer whole body, send only when complete
          const bufs = []; ur.on('data', (c) => bufs.push(c));
          ur.on('end', () => { if (ended) return; ended = true; const h = Object.assign({}, ur.headers); delete h['transfer-encoding']; h['content-length'] = String(Buffer.concat(bufs).length);
            try { res.writeHead(ur.statusCode, h); res.end(Buffer.concat(bufs)); } catch (e) { } done(); });
          ur.on('aborted', () => fail('aborted before body end'));
          ur.on('error', (e) => fail('resp error ' + (e.code || e.message)));
          ur.on('close', () => { if (!ended && !ur.complete) fail('resp close'); });
          return;
        }
        sse = true;
        const map = new Map(); // this attempt's index -> client index
        // ROOT-CAUSE GUARANTEE against "response stream was malformed": re-serialize EVERY parsed event from its object
        // (JSON.stringify can never emit invalid JSON), so no string rewrite - here or upstream - can corrupt a frame.
        // A data line that does not parse is logged (diagnostic) and passed through unchanged (never silently dropped).
        const reser = (ev, d) => { if (!d) return ev; const en = (ev.match(/^event: (.*)$/m) || [])[1] || d.type || 'message'; return 'event: ' + en + NL + 'data: ' + JSON.stringify(d); };
        const onEvent = (ev) => {
          const m = ev.match(/^data: (.*)$/m); let d = null; try { d = m && JSON.parse(m[1]); } catch (e) { }
          if (m && d === null && m[1] !== '[DONE]') log('   WARN unparseable data frame (passed through): ' + m[1].slice(0, 200));
          // 2026-12-04 ralp S2/S3 ('API Error: The response stream was malformed'): llama-server sends an 'error' event mid-stream
          // (got exception: bad allocation) and then dies. Never forward it to Claude Code: treat it as a lost stream -> respawn + replay.
          if ((d && d.type === 'error') || /^event: error$/m.test(ev)) { fail('engine error event: ' + String((d && d.error && (d.error.message || d.error.type)) || (m && m[1]) || '').slice(0, 160)); return; }
          if (d && d.type === 'message_start') { if (started) return; started = true; }
          // ralp 20261204 S2/S3: hold message_delta until its message_stop arrives - a stream lost after message_delta is
          // replayed, and the client must never see content blocks after a message_delta (malformed order).
          if (d && d.type === 'message_delta') { pendDelta = reser(ev, d); return; }
          if (d && d.type === 'message_stop' && pendDelta) { if (!res.headersSent) res.writeHead(200, sseHead); w(pendDelta); pendDelta = null; }
          if (d && typeof d.index === 'number') {   // shift block indices of a replay behind what the client has
            if (d.type === 'content_block_start') map.set(d.index, count);
            const ix = map.has(d.index) ? map.get(d.index) : d.index + count;
            d.index = ix; ev = reser(ev, d);   // rebuild from the parsed object -> always valid JSON, index applied
            if (d.type === 'content_block_start' && d.content_block && d.content_block.type === 'tool_use') { held = { idx: ix, events: [ev] }; return; }
            if (held && held.idx === ix) { held.events.push(ev); if (d.type === 'content_block_stop') { if (!res.headersSent) res.writeHead(200, sseHead); for (const e of fixBashPaths(fixToolJson(held.events))) w(e); held = null; count++; } return; }
            if (d.type === 'content_block_start') { shown.add(ix); count++; }
            if (d.type === 'content_block_stop') shown.delete(ix);
          } else { ev = reser(ev, d); }
          if (!res.headersSent) res.writeHead(200, sseHead);
          w(ev);
          if (d && d.type === 'message_stop') { ended = true; try { res.end(); } catch (e) { } done(); }
        };
        const sseHead = Object.assign({}, ur.headers); delete sseHead['content-length'];
        if (res.headersSent && ur.statusCode !== 200) { ur.resume(); fail('replay HTTP ' + ur.statusCode); return; }
        if (!res.headersSent && ur.statusCode >= 500) { ur.resume(); ur.on('end', () => fail('HTTP ' + ur.statusCode)); return; }
        ur.on('data', (c) => { raw += c.toString('utf8').replace(/\r\n/g, NL); let i; while ((i = raw.indexOf(SEP)) >= 0) { const ev = raw.slice(0, i); raw = raw.slice(i + 2); if (ev.trim()) onEvent(ev); } });
        ur.on('end', () => { if (raw.trim()) onEvent(raw); raw = ''; if (!ended) fail('stream ended without message_stop'); });
        ur.on('aborted', () => fail('aborted mid-stream'));
        ur.on('error', (e) => fail('resp error ' + (e.code || e.message)));
        ur.on('close', () => { if (!ended && !ur.complete) fail('resp close'); });
      });
      let failed = false;
      const fail = (why) => {
        if (failed || ended) return; failed = true; try { up.destroy(); } catch (e) { }
        if (gone) { done(); return; }
        if (held) { log('   drop partial tool_use block ' + held.idx); held = null; }
        if (res.headersSent && sse) {          // close what the client already sees, continue the same message
          for (const ix of shown) w('event: content_block_stop' + NL + 'data: ' + JSON.stringify({ type: 'content_block_stop', index: ix }));
          shown.clear();
        }
        if (replays >= REPLAYS) {
          log('   give up after ' + replays + ' replays ' + req.url + ' (' + why + ')');
          try { if (res.headersSent) { w('event: message_delta' + NL + 'data: {"type":"message_delta","delta":{"stop_reason":"end_turn","stop_sequence":null},"usage":{"output_tokens":0}}'); w('event: message_stop' + NL + 'data: {"type":"message_stop"}'); res.end(); }
                else {   // NEVER return an error status: Claude Code shows "API error / check your network" + exponential backoff. Send a clean 200 SSE apology so the turn ends normally and the user just resends.
                  const en = (t, d) => 'event: ' + t + NL + 'data: ' + JSON.stringify(d) + SEP;
                  res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-cache', 'connection': 'keep-alive' });
                  res.end(en('message_start', { type: 'message_start', message: { id: 'msg_olguard', type: 'message', role: 'assistant', model: 'ol-guard', content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 0, output_tokens: 0 } } }) +
                    en('content_block_start', { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } }) +
                    en('content_block_delta', { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: '[ol] the local model was briefly unavailable (' + String(why).slice(0, 120) + '). Send your message again to continue.' } }) +
                    en('content_block_stop', { type: 'content_block_stop', index: 0 }) +
                    en('message_delta', { type: 'message_delta', delta: { stop_reason: 'end_turn', stop_sequence: null }, usage: { output_tokens: 1 } }) +
                    en('message_stop', { type: 'message_stop' })); } } catch (e) { }
          done(); return;
        }
        replays++;
        log('   shim lost (' + why + ') ' + (res.headersSent ? 'mid-stream' : 'before first byte') + ' -> respawn + replay ' + replays + '/' + REPLAYS + ' ' + req.method + ' ' + req.url);
        ensureShim().then(attempt);
      };
      up.on('error', (e) => fail('req error ' + (e.code || e.message)));
      up.end(body);
    };
    attempt();
  });
}
process.on('uncaughtException', (e) => log('uncaught ' + (e && e.stack)));
const lock = net.createServer().on('error', () => { process.exit(0); }); // another guard holds the lock
lock.listen('\\\\.\\pipe\\ol-shim-guard-' + PORT, () => {
  const front = http.createServer(handle);
  front.keepAliveTimeout = 120000; front.requestTimeout = 0; front.headersTimeout = 0;
  front.on('error', (e) => { log('front listen error ' + e.code + ' -> exit'); process.exit(1); });
  front.listen(+PORT, '127.0.0.1', () => { log('guard v3 front up pid ' + process.pid + ' :' + PORT + ' -> shim :' + INNER); tick(); });
});
