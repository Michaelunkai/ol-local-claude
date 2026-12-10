// a08 fuzz: baseline = live code text extracted by line range (not required; no servers started)
const fs = require('fs');
const D = 'F:/AndroidStack/tmp/claude/s/930008509432/scratchpad/sub2/a08';
const SHIM = 'F:/backup/AI/aireb-tools/ol-shim.cjs';
const GUARD = 'F:/backup/AI/aireb-tools/ol-shim-guard.cjs';
const lines = (f) => fs.readFileSync(f, 'utf8').replace(/^\uFEFF/, '').split(/\r?\n/);
const sh = lines(SHIM), gd = lines(GUARD);
const liveParse = new Function(sh.slice(125, 153).join('\n') + '\nreturn parseFakeTool;')();
const liveRepair = new Function(gd.slice(36, 68).join('\n') + '\nreturn repairJson;')();
const fixed = require(D + '/toolcall-fix.cjs');

const TOOLS = [{ name: 'Agent', input_schema: { type: 'object', properties: {
  description: { type: 'string' }, prompt: { type: 'string' }, run_in_background: { type: 'boolean' }, timeout: { type: 'integer' } } } },
  { name: 'Bash', input_schema: { type: 'object', properties: { command: { type: 'string' }, run_in_background: { type: 'boolean' } } } }];
const body = Buffer.from(JSON.stringify({ tools: TOOLS }));
const P1 = 'Find X in "F:\\AndroidStack\\src" & report.\nSecond line: {"k": [1, 2]}\nTags <b>x</b> & <i>\nEnd with a backslash \\n literal';
const mkBlock = (i) => `<function=Agent>\n<parameter=description>\nagent ${i}\n</parameter>\n<parameter=prompt>\n${P1} #${i}\n</parameter>\n<parameter=run_in_background>\ntrue\n</parameter>\n</function>`;
const fourXml = [0, 1, 2, 3].map(mkBlock).join('\n');

const results = [];
const check = (id, name, ok, detail) => results.push([id, name, ok ? 'PASS' : 'FAIL', detail || '']);
const names = (r) => (Array.isArray(r) ? r : (r ? [r] : [])).map((c) => c.name + ':' + String(c.input.description));

// case 1: 4 parallel Agent blocks
{
  const live = names(liveParse(fourXml, body, TOOLS));
  check(1, 'live: 4 parallel Agent blocks -> 4 calls', live.length === 4, 'got ' + live.length);
  const fx = fixed.parseFakeToolAll(fourXml, body, TOOLS);
  const ok = fx.length === 4 && fx.every((c, i) => c.name === 'Agent' && c.input.prompt === P1 + ' #' + i && c.input.run_in_background === true);
  check(1, 'fix: 4 parallel calls, prompt intact, bool coerced', ok, 'got ' + fx.length);
}
// case 2: literal '</parameter>' and '<function=' inside a value
{
  const tricky = 'before </parameter> middle <function=Bash> after';
  const xml = `<function=Agent>\n<parameter=description>\nd\n</parameter>\n<parameter=prompt>\n${tricky}\n</parameter>\n</function>`;
  const live = liveParse(xml, body, TOOLS);
  check(2, 'live: value with </parameter> kept intact', !!live && live.input.prompt === tricky, live ? JSON.stringify(live.input.prompt).slice(0, 80) : 'null');
  const fx = fixed.parseFakeToolAll(xml, body, TOOLS);
  check(2, 'fix: value with </parameter> and <function= kept intact', fx.length === 1 && fx[0].input.prompt === tricky, 'n=' + fx.length + ' ' + (fx[0] ? JSON.stringify(fx[0].input.prompt).slice(0, 60) : ''));
}
// case 2b: value that is JSON-looking but is a string-typed field
{
  const xml = '<function=Agent>\n<parameter=description>\nd\n</parameter>\n<parameter=prompt>\n[]\n</parameter>\n</function>';
  const live = liveParse(xml, body, TOOLS);
  check('2b', 'live: string prompt "[]" stays string', !!live && live.input.prompt === '[]', live ? JSON.stringify(live.input.prompt) : 'null');
  const fx = fixed.parseFakeToolAll(xml, body, TOOLS);
  check('2b', 'fix: string prompt "[]" stays string', fx.length === 1 && fx[0].input.prompt === '[]', fx.length ? JSON.stringify(fx[0].input.prompt) : 'none');
}
// case 3: truncated JSON, every cut point of a 6KB valid payload; prompt must be a prefix of original
const big = JSON.stringify({ description: 'big', prompt: (P1 + ' ').repeat(60) + 'TAIL "q" \\ C:\\x\\y', run_in_background: false });
const bigPrompt = JSON.parse(big).prompt;
function cutCheck(repairFn, label) {
  let bad = 0, first = null, n = 0;
  for (let i = 1; i < big.length; i += 7) {
    n++; const cut = big.slice(0, i); let o;
    try { o = JSON.parse(repairFn(cut)); } catch (e) { bad++; first = first || 'throw@' + i; continue; }
    if (!o || typeof o !== 'object' || Array.isArray(o)) { bad++; first = first || 'nonobj@' + i; continue; }
    if (typeof o.prompt === 'string' && !bigPrompt.startsWith(o.prompt)) { bad++; first = first || 'corrupt@' + i + ' ' + JSON.stringify(o.prompt).slice(-40); }
  }
  return { label, n, bad, first };
}
{
  const r = cutCheck(liveRepair, 'live');
  check(3, 'live: truncated JSON repaired, prompt never corrupted (' + r.n + ' cuts)', r.bad === 0, r.bad + ' bad; ' + r.first);
  const f = cutCheck(fixed.repairJsonFixed, 'fix');
  check(3, 'fix: same sweep', f.bad === 0, f.bad + ' bad; ' + f.first);
}
// case 3b: truncated, but a string holds ",}" -> live strip regex edits string content
{
  const s = '{"prompt":"edit s,} here","x":1';
  const o = JSON.parse(liveRepair(s));
  check('3b', 'live: ",}" inside string preserved on repair', o.prompt === 'edit s,} here', JSON.stringify(o.prompt));
  const o2 = JSON.parse(fixed.repairJsonFixed(s));
  check('3b', 'fix: ",}" inside string preserved on repair', o2.prompt === 'edit s,} here', JSON.stringify(o2.prompt));
}
// case 4: valid 6KB JSON must pass through byte-identical
{
  const v = JSON.stringify({ description: 'v', prompt: P1.repeat(40) + ' ,} ,] \'q\' ' + 'x'.repeat(5000), run_in_background: true });
  check(4, 'live: valid 6KB JSON unchanged', v.length > 6000 && liveRepair(v) === v, 'len ' + v.length);
  check(4, 'fix: valid 6KB JSON unchanged', fixed.repairJsonFixed(v) === v, 'len ' + v.length);
}
// case 5: typed coercion through Qwen XML
{
  const xml = '<function=Bash>\n<parameter=command>\nls\n</parameter>\n<parameter=run_in_background>\nTrue\n</parameter>\n</function>';
  const live = liveParse(xml, body, TOOLS);
  check(5, 'live: run_in_background "True" -> true', !!live && live.input.run_in_background === true, live ? JSON.stringify(live.input) : 'null');
  const xml2 = '<function=Agent>\n<parameter=description>\nd\n</parameter>\n<parameter=timeout>\n5000\n</parameter>\n<parameter=prompt>\np\n</parameter>\n</function>';
  const l2 = liveParse(xml2, body, TOOLS);
  check(5, 'live: timeout "5000" -> 5000', !!l2 && l2.input.timeout === 5000, l2 ? JSON.stringify(l2.input) : 'null');
  const f = fixed.parseFakeToolAll(xml, body, TOOLS);
  check(5, 'fix: run_in_background "True" -> true', f.length === 1 && f[0].input.run_in_background === true);
  const f2 = fixed.parseFakeToolAll(xml2, body, TOOLS);
  check(5, 'fix: timeout "5000" -> 5000', f2.length === 1 && f2[0].input.timeout === 5000);
}
const w = Math.max(...results.map((r) => String(r[1]).length));
for (const r of results) console.log(String(r[0]).padEnd(4), String(r[1]).padEnd(w), r[2], r[3]);
const fails = results.filter((r) => r[2] === 'FAIL').length;
console.log('\n' + (results.length - fails) + '/' + results.length + ' pass');
process.exitCode = 0;
