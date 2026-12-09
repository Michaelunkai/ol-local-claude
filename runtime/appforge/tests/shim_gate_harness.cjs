// shim_gate_harness.cjs - end-to-end proof of the appforge gate inside the REAL ol-shim.cjs.
//
// README: starts a fake Anthropic upstream on 127.0.0.1:21499 (records every /v1/messages body,
// answers with Anthropic SSE per scenario marker) and spawns `node ol-shim.cjs 21497 21499` with
// OL_SHIM_LOG set to a temp log. It never touches the live ool shim (21465/21467/21449) and never
// edits ol-shim.cjs or ol-appgate.cjs. Scenarios:
//   S1 rewrite      raw `adb install` Bash tool_use -> client gets `appforge install-apk "..."`
//   S2 system law   app prompt -> upstream system has APP_LAW; non-app prompt -> no APP_LAW
//   S3 done gate    app text-only "Done!" w/o VERDICT -> 2nd upstream request has "[appforge-gate]";
//                   with tool_result "VERDICT: INSTALLED + VERIFIED (android-java)" -> no gate request
// Run: node F:/backup/AI/aireb-tools/appforge/tests/shim_gate_harness.cjs
// Exit 0 only if all scenarios pass. Spawned shim and fake server are killed at the end (also on failure).
'use strict';
const http = require('http');
const fs = require('fs');
const path = require('path');
const net = require('net');
const { spawn } = require('child_process');

const SHIM = 'F:/backup/AI/aireb-tools/ol-shim.cjs';
const LISTEN = 21497, UP = 21499;
const LOGDIR = 'C:/Temp/claude/s/184654030369/scratchpad';
fs.mkdirSync(LOGDIR, { recursive: true });
const LOGF = path.join(LOGDIR, 'shim_gate_' + Date.now() + '.log');
const ADB_CMD = 'adb install -r app/build/outputs/apk/debug/app-debug.apk';
const APP_PROMPT = 'Create and install an Android app that counts taps';
const SHOW_BOOT = process.env.HARNESS_VERBOSE === '1';

const upstream = []; // every /v1/messages request seen by fake upstream: {body, raw}

function sse(events) {
  return events.map(([t, d]) => 'event: ' + t + '\ndata: ' + JSON.stringify(d) + '\n\n').join('');
}
const msgStart = () => ['message_start', { type: 'message_start', message: { id: 'msg_fake', type: 'message', role: 'assistant', model: 'fake', content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 1, output_tokens: 1 } } }];
function textReply(text) {
  return sse([msgStart(),
    ['content_block_start', { type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } }],
    ['content_block_delta', { type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text } }],
    ['content_block_stop', { type: 'content_block_stop', index: 0 }],
    ['message_delta', { type: 'message_delta', delta: { stop_reason: 'end_turn', stop_sequence: null }, usage: { output_tokens: 5 } }],
    ['message_stop', { type: 'message_stop' }]]);
}
function bashReply(command) {
  const full = JSON.stringify({ command });
  const parts = [];
  for (let i = 0; i < full.length; i += 10) parts.push(full.slice(i, i + 10));   // streamed as input_json_delta chunks
  return sse([msgStart(),
    ['content_block_start', { type: 'content_block_start', index: 0, content_block: { type: 'tool_use', id: 'toolu_1', name: 'Bash', input: {} } }],
    ...parts.map((p) => ['content_block_delta', { type: 'content_block_delta', index: 0, delta: { type: 'input_json_delta', partial_json: p } }]),
    ['content_block_stop', { type: 'content_block_stop', index: 0 }],
    ['message_delta', { type: 'message_delta', delta: { stop_reason: 'tool_use', stop_sequence: null }, usage: { output_tokens: 5 } }],
    ['message_stop', { type: 'message_stop' }]]);
}
function json(res, obj) { res.writeHead(200, { 'content-type': 'application/json' }); res.end(JSON.stringify(obj)); }

const fake = http.createServer((req, res) => {
  const chunks = [];
  req.on('data', (c) => chunks.push(c));
  req.on('end', () => {
    const raw = Buffer.concat(chunks).toString('utf8');
    if (req.url.startsWith('/api/version')) return json(res, { version: 'fake' });
    if (req.url.startsWith('/api/ps')) return json(res, { models: [] });
    if (req.url === '/health' || req.url.startsWith('/v1/models')) return json(res, { status: 'ok', data: [] });
    if (req.url.startsWith('/v1/messages')) {
      let body = {}; try { body = JSON.parse(raw); } catch (e) { }
      upstream.push({ body, raw });
      const all = JSON.stringify(body.messages || []);
      res.writeHead(200, { 'content-type': 'text/event-stream' });
      if (all.includes('MARK_S1')) return res.end(bashReply(ADB_CMD));
      return res.end(textReply('Done! The app is installed.'));
    }
    res.writeHead(404); res.end();
  });
});

function callShim(userText, extra = []) {
  const body = {
    model: 'ol-shim', max_tokens: 1024, stream: true, system: 'You are a coding agent.',
    // thinking enabled = the client's own stream: shim takes the mainPump path (APP gate + rewrites run there)
    ...(process.env.HARNESS_THINKING === 'off' ? {} : { thinking: { type: 'enabled', budget_tokens: 1024 } }),
    tools: [{ name: 'Bash', description: 'Run a shell command', input_schema: { type: 'object', properties: { command: { type: 'string' } } } }],
    messages: [{ role: 'user', content: userText }, ...extra],
  };
  return new Promise((resolve, reject) => {
    const r = http.request({ host: '127.0.0.1', port: LISTEN, path: '/v1/messages', method: 'POST', timeout: 60000,
      headers: { 'content-type': 'application/json', 'anthropic-version': '2023-06-01' } }, (res) => {
      let d = ''; res.on('data', (c) => (d += c)); res.on('end', () => resolve({ status: res.statusCode, raw: d }));
    });
    r.on('timeout', () => { r.destroy(); reject(new Error('client timeout')); });
    r.on('error', reject);
    r.end(JSON.stringify(body));
  });
}

// Reassemble tool_use inputs and text from the shim's SSE reply.
function parseSSE(raw) {
  const blocks = new Map(); const out = { tools: [], text: '' };
  for (const ev of raw.split(/\n\n/)) {
    const m = ev.match(/^data: (.*)$/m); if (!m) continue;
    let d; try { d = JSON.parse(m[1]); } catch (e) { continue; }
    if (d.type === 'content_block_start') blocks.set(d.index, { type: d.content_block.type, name: d.content_block.name, json: '' });
    else if (d.type === 'content_block_delta') {
      const b = blocks.get(d.index) || {};
      if (d.delta.type === 'input_json_delta') b.json = (b.json || '') + d.delta.partial_json;
      if (d.delta.type === 'text_delta') out.text += d.delta.text;
      blocks.set(d.index, b);
    } else if (d.type === 'content_block_stop') {
      const b = blocks.get(d.index); if (b && b.type === 'tool_use') { let input = null; try { input = JSON.parse(b.json); } catch (e) { } out.tools.push({ name: b.name, input, raw: b.json }); }
    }
  }
  return out;
}

const waitPort = (port, ms) => new Promise((resolve, reject) => {
  const t0 = Date.now();
  const tryOnce = () => {
    const s = net.connect(port, '127.0.0.1');
    s.on('connect', () => { s.destroy(); resolve(); });
    s.on('error', () => { s.destroy(); if (Date.now() - t0 > ms) reject(new Error('port ' + port + ' not up')); else setTimeout(tryOnce, 200); });
  };
  tryOnce();
});

async function main() {
  const results = [];
  const check = (name, ok, detail) => { results.push({ name, ok }); console.log((ok ? 'PASS ' : 'FAIL ') + name + (detail ? ' - ' + detail : '')); };
  let shim = null;
  try {
    await new Promise((ok) => fake.listen(UP, '127.0.0.1', ok));
    const env = Object.assign({}, process.env, { OL_SHIM_LOG: LOGF, OL_ENGINE: 'ollama' });
    delete env.OL_SHIM_APPGATE; delete env.OL_SHIM_DUMP;
    shim = spawn(process.execPath, [SHIM, String(LISTEN), String(UP)], { env, stdio: ['ignore', 'pipe', 'pipe'] });
    if (SHOW_BOOT) { shim.stdout.on('data', (d) => process.stdout.write('[shim] ' + d)); shim.stderr.on('data', (d) => process.stdout.write('[shim!] ' + d)); }
    shim.on('exit', (c) => { if (c !== null) console.log('[shim exited code ' + c + ']'); });
    await waitPort(LISTEN, 15000);

    // S1 rewrite
    let n0 = upstream.length;
    const r1 = await callShim('MARK_S1 install the debug build on the phone', []);
    const p1 = parseSSE(r1.raw);
    const cmd1 = (p1.tools[0] && p1.tools[0].input && p1.tools[0].input.command) || '';
    const want1 = 'appforge install-apk "app/build/outputs/apk/debug/app-debug.apk"';
    check('S1 rewrite: adb install -> appforge install-apk', cmd1.includes(want1), 'client command: ' + (cmd1 || p1.tools[0] && p1.tools[0].raw || r1.raw.slice(0, 300)));

    // S2 system law
    n0 = upstream.length;
    await callShim(APP_PROMPT);
    const appReq = upstream.slice(n0)[0];
    const appSys = appReq ? JSON.stringify(appReq.body.system || '') : '';
    check('S2 app prompt -> APP_LAW in system', !!appReq && appSys.includes('appforge'), appReq ? 'system has appforge=' + appSys.includes('appforge') + ' len=' + appSys.length : 'no upstream request');

    n0 = upstream.length;
    await callShim('list the files in this folder');
    const plainReq = upstream.slice(n0)[0];
    const plainSys = plainReq ? JSON.stringify(plainReq.body.system || '') : '';
    check('S2 non-app prompt -> no APP_LAW', !!plainReq && !plainSys.includes('APP LAW (appforge)') && !plainSys.includes('appforge'), plainReq ? 'system has appforge=' + plainSys.includes('appforge') : 'no upstream request');

    // S3a done gate: text-only, no VERDICT in history -> second upstream request carries [appforge-gate]
    n0 = upstream.length;
    const r3a = await callShim(APP_PROMPT + ' MARK_S3A');
    const win3a = upstream.slice(n0);
    const gate3a = win3a.findIndex((u) => JSON.stringify(u.body.messages || []).includes('[appforge-gate]'));
    check('S3a no VERDICT -> 2nd request contains [appforge-gate]', gate3a >= 1, 'upstream requests=' + win3a.length + ' gateAt=' + gate3a + ' client text=' + parseSSE(r3a.raw).text.slice(0, 60));

    // S3b with VERDICT in history -> no gate request
    n0 = upstream.length;
    const hist = [
      { role: 'assistant', content: [{ type: 'tool_use', id: 'toolu_v', name: 'Bash', input: { command: 'appforge verify .' } }] },
      { role: 'user', content: [{ type: 'tool_result', tool_use_id: 'toolu_v', content: 'VERDICT: INSTALLED + VERIFIED (android-java)' }] },
    ];
    await callShim(APP_PROMPT + ' MARK_S3B', hist);
    const win3b = upstream.slice(n0);
    const gate3b = win3b.some((u) => JSON.stringify(u.body.messages || []).includes('[appforge-gate]'));
    check('S3b VERDICT in history -> no [appforge-gate] request', !gate3b, 'upstream requests=' + win3b.length);

    // S3c proves the path under test: thinking-off mode must reach upstream with thinking disabled (pass-through gate path)
    const wantT = process.env.HARNESS_THINKING === 'off' ? 'disabled' : 'enabled';
    const gotT = (win3a[0] && win3a[0].body.thinking && win3a[0].body.thinking.type) || 'absent';
    check('S3c upstream thinking=' + wantT + ' (mode ' + (process.env.HARNESS_THINKING || 'default') + ')', gotT === wantT, 'upstream thinking=' + gotT);
  } catch (e) {
    console.log('ERROR ' + (e && e.stack || e));
  } finally {
    if (shim && !shim.killed) { try { shim.kill(); } catch (e) { } }
    try { fake.close(); } catch (e) { }
    await new Promise((r) => setTimeout(r, 300));
  }
  const allOk = results.length === 6 && results.every((r) => r.ok);
  if (!allOk) {
    console.log('--- shim log (APPGATE / errors / tail) ---');
    try {
      const lines = fs.readFileSync(LOGF, 'utf8').split(/\r?\n/);
      const pick = lines.filter((l) => /APPGATE|uncaught|error|retry|gate/i.test(l)).slice(-30);
      console.log(pick.length ? pick.join('\n') : lines.slice(-20).join('\n'));
    } catch (e) { console.log('(no shim log at ' + LOGF + ')'); }
  }
  console.log('LOG ' + LOGF);
  console.log(allOk ? 'ALL PASS' : 'FAILED (' + results.filter((r) => !r.ok).length + ' of ' + results.length + ')');
  process.exitCode = allOk ? 0 : 1;
}

main();
