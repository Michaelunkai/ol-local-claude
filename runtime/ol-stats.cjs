// ol-stats: per-request ttft / tok/s / tokens from the shim log. Usage: node ol-stats.cjs [N=10] [logfile]
const fs = require('fs'), os = require('os');
const n = +(process.argv[2] || 10);
const cands = [process.argv[3], process.env.OL_SHIM_LOG, os.tmpdir() + '/ol-shim.log', 'C:/Temp/ol-shim.log', 'F:/backup/AI/aireb-tools/ol-shim.log'].filter(Boolean);
const f = cands.find((p) => { try { return fs.statSync(p).size > 0; } catch (e) { return false; } });
if (!f) { console.log('ol-stats: no shim log found (tried ' + cands.join(', ') + ')'); process.exit(1); }
const rows = [];
for (const l of fs.readFileSync(f, 'utf8').split('\n')) {
  const m = l.match(/->\s+200\s+(\d+)ms ttfb=(\d+)ms\s*(?:"input_tokens":(\d+))?\s*(?:"output_tokens":(\d+))?/);
  if (!m) continue;
  const total = +m[1], ttft = +m[2], out = +(m[4] || 0), gen = Math.max(total - ttft, 1);
  rows.push({ total, ttft, inp: +(m[3] || 0), out, gen, tps: (out && gen >= 300) ? out / (gen / 1000) : 0 });
}
if (!rows.length) { console.log('ol-stats: no completed requests in ' + f); process.exit(0); }
const last = rows.slice(-n);
console.log('ol-stats (' + f + ') last ' + last.length + ' of ' + rows.length + ' requests');
console.log('#   ttft_ms   total_ms   in_tok   out_tok   tok/s');
last.forEach((r, i) => console.log(String(rows.length - last.length + i + 1).padEnd(4) + String(r.ttft).padEnd(10) + String(r.total).padEnd(11) + String(r.inp).padEnd(9) + String(r.out).padEnd(10) + r.tps.toFixed(1)));
const avg = (k) => last.reduce((a, r) => a + r[k], 0) / last.length;
const dec = last.filter((r) => r.tps > 0), dTok = dec.reduce((a, r) => a + r.out, 0), dMs = dec.reduce((a, r) => a + r.gen, 0);
console.log('avg ttft ' + avg('ttft').toFixed(0) + ' ms | decode tok/s (rows with >=300 ms gen, token-weighted) ' + (dMs ? (dTok / (dMs / 1000)).toFixed(1) : 'n/a') + ' | total out tokens ' + last.reduce((a, r) => a + r.out, 0));
