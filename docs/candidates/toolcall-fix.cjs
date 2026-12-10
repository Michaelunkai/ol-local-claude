// a08 candidate fixes (scratch only). Not wired into live files.
const TRAIL = (s) => { // strip ",}" / ",]" only outside JSON strings
  let out = '', inS = false, esc = false;
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (inS) { out += ch; if (esc) esc = false; else if (ch === '\\') esc = true; else if (ch === '"') inS = false; continue; }
    if (ch === '"') { inS = true; out += ch; continue; }
    if (ch === ',') { let j = i + 1; while (j < s.length && /\s/.test(s[j])) j++; if (s[j] === '}' || s[j] === ']') continue; }
    out += ch;
  }
  return out;
};
const repairJsonFixed = (raw) => {
  let t = String(raw == null ? '' : raw).trim();
  if (!t) return '{}';
  try { JSON.parse(t); return t; } catch (e) { }
  t = t.replace(/^```(?:json)?\s*|\s*```$/g, '');
  const i0 = t.search(/[{\[]/); if (i0 > 0) t = t.slice(i0);
  const tryP = (x) => { try { const v = JSON.parse(x); return (v && typeof v === 'object') ? JSON.stringify(v) : null; } catch (e) { return null; } };
  let r = tryP(t); if (r) return r;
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
  for (const c of cands) { r = tryP(c) || tryP(TRAIL(c)); if (r) return r; }
  const loose = TRAIL(out.replace(/'([^'\\]*)'/g, '"$1"').replace(/([{,]\s*)([A-Za-z_][\w-]*)\s*:/g, '$1"$2":'));
  r = tryP(loose + close()); if (r) return r;
  return '{}';
};
// Qwen XML: all calls, in order; sequential parser so '</parameter>' or '<function=' inside a value do not end it
const parseFakeToolAll = (text, bodyX, escT) => {
  let tl = [];
  try { const j = JSON.parse(bodyX.toString('utf8')); tl = ((Array.isArray(j.tools) && j.tools.length) ? j.tools : escT) || []; } catch (e) { return []; }
  const names = tl.map((x) => x && x.name).filter(Boolean);
  if (!names.length) return [];
  const s = String(text || '');
  const calls = [];
  const coerce = (name, input) => { const pr = (tl.find((x) => x && x.name === name) || {}).input_schema; const props = (pr && pr.properties) || {};
    for (const k of Object.keys(input)) { const ty = props[k] && props[k].type, v = input[k]; if (typeof v !== 'string') continue;
      if ((ty === 'number' || ty === 'integer') && /^\s*-?\d+(\.\d+)?\s*$/.test(v)) input[k] = +v;
      else if (ty === 'boolean' && /^\s*(true|false)\s*$/i.test(v)) input[k] = /true/i.test(v); } return input; };
  let pos = 0;
  const fnRe = /<function=([\w.-]+)>/g;
  for (;;) {
    fnRe.lastIndex = pos; const m = fnRe.exec(s); if (!m) break;
    const name = m[1]; let p = m.index + m[0].length; const input = {};
    for (;;) {
      const rest = s.slice(p);
      const pm = /^\s*<parameter=([\w.-]+)>/.exec(rest);
      if (pm) {
        const vStart = p + pm[0].length;
        const endRe = /\n?<\/parameter>(?=\s*(?:<parameter=|<\/function>|<\/tool_call>|<function=|$))/g;
        endRe.lastIndex = vStart; const em = endRe.exec(s);
        const end = em ? em.index : s.length;
        let v = s.slice(vStart, end).replace(/^\n/, '');
        const ty = ((tl.find((x) => x && x.name === name) || {}).input_schema || {}).properties || {};
        const pty = ty[pm[1]] && ty[pm[1]].type;
        if (pty !== 'string' && /^\s*[\[{]/.test(v)) { try { v = JSON.parse(v); } catch (e) { } }
        input[pm[1]] = v;
        p = em ? em.index + em[0].length : s.length; if (!em) break; continue;
      }
      const fm = /^\s*<\/function>/.exec(rest); if (fm) p += fm[0].length;
      break;
    }
    if (names.includes(name) && Object.keys(input).length) calls.push({ name, input: coerce(name, input) });
    pos = p;
  }
  if (calls.length) return calls;
  const jx = [...s.matchAll(/<tool_call>\s*(\{[\s\S]*?\})\s*<\/tool_call>/g)];
  for (const x of jx) { try { const o = JSON.parse(x[1]); const input = o.arguments || o.input || o.parameters;
    if (names.includes(o.name) && input && typeof input === 'object') calls.push({ name: o.name, input }); } catch (e) { } }
  return calls;
};
module.exports = { repairJsonFixed, parseFakeToolAll, TRAIL };
