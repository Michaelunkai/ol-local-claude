'use strict';
const test = require('node:test');
const assert = require('node:assert');
const path = require('node:path');
const g = require(path.join(__dirname, '../../docs/candidates/ol-subgate.cjs'));

const U = (t) => ({ role: 'user', content: t });
const A = (...blocks) => ({ role: 'assistant', content: blocks });
const ag = (i) => ({ type: 'tool_use', id: 't' + i, name: 'Agent', input: { prompt: 'slice ' + i } });

test('exports', () => {
  assert.deepStrictEqual(Object.keys(g).sort(), ['askRule', 'doneNudge', 'parseSub', 'subAction', 'subLaw']);
});

test('parseSub: N and mission', () => {
  assert.deepStrictEqual(g.parseSub('/sub 4 build a todo CLI'), { active: true, n: 4, mission: 'build a todo CLI' });
  assert.deepStrictEqual(g.parseSub('  /sub 3   audit  the   repo  '), { active: true, n: 3, mission: 'audit the repo' });
  assert.deepStrictEqual(g.parseSub('<command-name>/sub</command-name><command-args>5 fix login</command-args>'), { active: true, n: 5, mission: 'fix login' });
});

test('parseSub: missing pieces and inactive', () => {
  assert.deepStrictEqual(g.parseSub('/sub build a thing'), { active: true, n: null, mission: 'build a thing' });
  assert.deepStrictEqual(g.parseSub('/sub 4'), { active: true, n: 4, mission: null });
  assert.deepStrictEqual(g.parseSub('/sub'), { active: true, n: null, mission: null });
  assert.deepStrictEqual(g.parseSub('/sub 99 x'), { active: true, n: null, mission: '99 x' });
  assert.strictEqual(g.parseSub('hello 4 agents').active, false);
  assert.strictEqual(g.parseSub('/subway 4').active, false);
  assert.strictEqual(g.parseSub(null).active, false);
});

test('subAction: law vs ask', () => {
  const law = g.subAction([U('/sub 3 review the parser')]);
  assert.strictEqual(law.kind, 'law');
  assert.ok(law.text.includes('Dispatch exactly 3 Agent tool calls in ONE assistant message'));
  assert.ok(law.text.length <= 900);
  const ask = g.subAction([U('/sub review the parser')]);
  assert.strictEqual(ask.kind, 'ask');
  assert.ok(ask.text.includes('Do NOT call any tool'));
  assert.strictEqual(g.subAction([U('hi')]), null);
});

test('subLaw: long mission stays under 900 chars', () => {
  const s = g.subLaw({ n: 2, mission: 'x'.repeat(5000) });
  assert.ok(s.length <= 900, 'len ' + s.length);
});

test('doneNudge: correct N -> null', () => {
  assert.strictEqual(g.doneNudge([U('/sub 2 m'), A(ag(1), ag(2))]), null);
});

test('doneNudge: fewer and more than N -> exact count', () => {
  const few = g.doneNudge([U('/sub 3 m'), A(ag(1), ag(2))]);
  assert.ok(few && few.includes('You sent 2 Agent') && few.includes('EXACTLY 3'));
  const more = g.doneNudge([U('/sub 2 m'), A(ag(1), ag(2), ag(3))]);
  assert.ok(more && more.includes('You sent 3 Agent') && more.includes('EXACTLY 2'));
});

test('doneNudge: plain text with no dispatch -> nudge; after dispatch -> null', () => {
  assert.ok(g.doneNudge([U('/sub 2 m'), A({ type: 'text', text: 'I will do it myself' })]).includes('Dispatch EXACTLY 2'));
  const after = [U('/sub 2 m'), A(ag(1), ag(2)), U([{ type: 'tool_result', tool_use_id: 't1', content: 'ok' }]), A({ type: 'text', text: 'Report done' })];
  assert.strictEqual(g.doneNudge(after), null);
});

test('doneNudge: no nudge when N or mission missing, or non-sub', () => {
  assert.strictEqual(g.doneNudge([U('/sub m'), A({ type: 'text', text: 'Which N?' })]), null);
  assert.strictEqual(g.doneNudge([U('/sub 2'), A({ type: 'text', text: 'Which mission?' })]), null);
  assert.strictEqual(g.doneNudge([U('make a cake'), A({ type: 'text', text: 'ok' })]), null);
});

test('doneNudge: caps at MAX_NUDGES gate messages', () => {
  const gate = (t) => U('[subgate] ' + t);
  const m = [U('/sub 2 m'), gate('a'), gate('b'), A({ type: 'text', text: 'x' })];
  assert.strictEqual(g.doneNudge(m), null);
});

test('tool_result-only user turns do not hide the sub prompt', () => {
  const m = [U('/sub 3 m'), A(ag(1)), { role: 'user', content: [{ type: 'tool_result', tool_use_id: 't1', content: 'ok' }] }, A(ag(2), ag(3))];
  assert.ok(g.doneNudge(m).includes('You sent 2 Agent') && g.doneNudge(m).includes('EXACTLY 3'));
  assert.strictEqual(g.subAction(m).kind, 'law');
});

test('no mutation of input', () => {
  const m = [U('/sub 2 m'), A(ag(1))];
  const snap = JSON.stringify(m);
  g.doneNudge(m); g.subAction(m);
  assert.strictEqual(JSON.stringify(m), snap);
});
