'use strict';
// b06 scratch tests: gaps in the ol lane. Engine-free, network-free.
// Pulls slimText / trimCtx / thinking-conflict block verbatim from the shim source so the test tracks the real code.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const vm = require('vm');

const SHIM = require('path').join(__dirname, '../../runtime/ol-shim.cjs');
const src = fs.readFileSync(SHIM, 'utf8');

function slice(from, to) {
  const a = src.indexOf(from); assert.ok(a >= 0, 'marker missing: ' + from);
  const b = src.indexOf(to, a + 1); assert.ok(b > a, 'end marker missing: ' + to);
  return src.slice(a, b);
}
const ctxSrc = slice('const slimText = ', 'const slimReq = ') + slice('const trimCtx = ', '\nhttp.createServer');
const ctx = { log: () => {}, Buffer, JSON, process: { env: {} }, __dirname: 'x', Math, Map, Object, Array, String, Number, RegExp, Error };
vm.createContext(ctx);
const { slimText, trimCtx } = vm.runInContext(ctxSrc + '\n;({ slimText, trimCtx })', ctx);

// synthetic data (a06 style): fixed prompt parts like the real Claude Code system text
function bigSystem() {
  const defer = ['The following deferred tools are now available via ToolSearch', ...Array.from({ length: 60 }, (_, i) => 'mcp__srv' + (i % 4) + '__tool_' + i), ''].join('\n');
  const agents = ['Available agent types for the Agent tool', ...Array.from({ length: 40 }, (_, i) => '- agent' + i + ': does thing ' + i + ' ' + 'x'.repeat(120) + ' (Tools: All)'), ''].join('\n');
  const skills = ['The following skills are available for use with the Skill tool', ...Array.from({ length: 40 }, (_, i) => '- skill' + i + ': ' + 'y'.repeat(150)), ''].join('\n');
  const mcp = ['# MCP Server Instructions', '## srv', 'z'.repeat(2000), ''].join('\n');
  return [defer, agents, skills, mcp].join('\n\n');
}

test('slimText is deterministic: same input gives identical output every call', () => {
  const s = bigSystem();
  assert.ok(s.length > 3000);
  const a = slimText(s), b = slimText(s), c = slimText(String(s));
  assert.strictEqual(a, b);
  assert.strictEqual(a, c);
});

test('slimText shrinks fixed prompt parts and keeps short input untouched', () => {
  const s = bigSystem();
  const out = slimText(s);
  assert.ok(out.length < s.length, 'expected shrink');
  assert.ok(out.includes('mcp__srv0__* (15 tools)'), 'deferred tools collapsed per MCP server');
  assert.ok(!out.includes('does thing 5 '), 'agent description dropped');
  assert.strictEqual(slimText('short text'), 'short text');
  assert.strictEqual(slimText(undefined), undefined);
});

// build a conversation: user prompt, then N assistant(tool_use)/user(tool_result) pairs, big tool results
function convo(n, bytes) {
  const ms = [{ role: 'user', content: 'start task ' + 'p'.repeat(200) }];
  for (let i = 0; i < n; i++) {
    const id = 'toolu_' + i;
    ms.push({ role: 'assistant', content: [{ type: 'text', text: 'step ' + i }, { type: 'tool_use', id, name: 'Read', input: { file_path: 'F:/a/' + i + '.txt' } }] });
    ms.push({ role: 'user', content: [{ type: 'tool_result', tool_use_id: id, content: 'R' + i + ' ' + 'd'.repeat(bytes) }] });
  }
  ms.push({ role: 'user', content: 'final question ' + 'q'.repeat(bytes) });
  return ms;
}

function pairingOk(ms) {
  // messages[0] must be user, messages[1] assistant (when present)
  if (ms[0].role !== 'user') return 'first not user';
  if (ms.length > 1 && ms[1].role !== 'assistant') return 'second not assistant';
  const seen = new Set();
  for (let i = 0; i < ms.length; i++) {
    const m = ms[i];
    if (!Array.isArray(m.content)) continue;
    for (const b of m.content) {
      if (b.type === 'tool_use') seen.add(b.id);
      if (b.type === 'tool_result') {
        if (!seen.has(b.tool_use_id)) {
          // allowed only if it was converted to text (the shim does this for messages[0])
          if (i !== 0) return 'orphan tool_result ' + b.tool_use_id + ' at msg ' + i;
        }
      }
    }
  }
  return null;
}

test('over-context shrink keeps tool_use/tool_result pairing and fits target', () => {
  const ms = convo(30, 6000);
  const body = Buffer.from(JSON.stringify({ model: 'x', max_tokens: 1000, messages: ms, system: 'sys' }), 'utf8');
  const np = 40000;                 // measured prompt tokens for this body
  const nc = 16384;                 // n_ctx
  const out = trimCtx(body, np, nc, 1);
  assert.ok(out && out.length < body.length, 'trim must shrink');
  const j = JSON.parse(out.toString('utf8'));
  assert.strictEqual(pairingOk(j.messages), null);
  // every tool_result that survived must still have its tool_use
  const ids = new Set(); for (const m of j.messages) if (Array.isArray(m.content)) for (const b of m.content) if (b.type === 'tool_use') ids.add(b.id);
  for (const m of j.messages) if (Array.isArray(m.content)) for (const b of m.content) if (b.type === 'tool_result') assert.ok(ids.has(b.tool_use_id), 'orphan ' + b.tool_use_id);
  // newest turns survive
  assert.ok(JSON.stringify(j.messages.slice(-1)).includes('final question'));
});

test('over-context shrink drops old turns but never leaves messages[1] as a user turn', () => {
  const ms = convo(40, 3000);
  const body = Buffer.from(JSON.stringify({ model: 'x', max_tokens: 500, messages: ms }), 'utf8');
  const out = trimCtx(body, 200000, 8192, 2);
  assert.ok(out, 'expected a trimmed body');
  const j = JSON.parse(out.toString('utf8'));
  assert.ok(j.messages.length < ms.length, 'old messages dropped');
  assert.strictEqual(j.messages[1].role, 'assistant');
  assert.strictEqual(pairingOk(j.messages), null);
});

test('trimCtx returns null when nothing can be cut', () => {
  const body = Buffer.from(JSON.stringify({ messages: [{ role: 'user', content: 'a' }] }), 'utf8');
  assert.strictEqual(trimCtx(body, 10, 131072, 1), null);
  assert.strictEqual(trimCtx(Buffer.from('not json'), 10, 131072, 1), null);
});

// thinking-conflict: the exact statement from the shim (2026-12-07 rule). Extracted verbatim.
const conflictLine = (() => {
  const key = 'if (j.chat_template_kwargs && j.chat_template_kwargs.enable_thinking === false) { delete j.reasoning_effort;';
  const a = src.indexOf(key); assert.ok(a >= 0, 'thinking-conflict rule not found in shim');
  return src.slice(a, src.indexOf('\n', a));
})();

function applyConflict(j) { vm.runInNewContext(conflictLine, { j }); return j; }

test('thinking-conflict: enable_thinking=false strips every effort setting', () => {
  const j = applyConflict({
    reasoning_effort: 'high', output_config: { effort: 'high' },
    chat_template_kwargs: { enable_thinking: false, reasoning_effort: 'high', keep: 1 },
  });
  assert.strictEqual(j.reasoning_effort, undefined);
  assert.strictEqual(j.output_config, undefined);
  assert.strictEqual(j.chat_template_kwargs.reasoning_effort, undefined);
  assert.strictEqual(j.chat_template_kwargs.enable_thinking, false);
  assert.strictEqual(j.chat_template_kwargs.keep, 1, 'unrelated kwargs kept');
});

test('thinking-conflict: thinking on leaves effort settings alone', () => {
  const j = applyConflict({ reasoning_effort: 'high', chat_template_kwargs: { enable_thinking: true, reasoning_effort: 'high' } });
  assert.strictEqual(j.reasoning_effort, 'high');
  assert.strictEqual(j.chat_template_kwargs.reasoning_effort, 'high');
});
