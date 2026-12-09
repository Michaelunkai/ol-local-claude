// ol status line = the user's normal one (cc-statusline.mjs: "CC on|off | model") + the local model's LIVE meter,
// written every 250 ms by ol-shim (ol-tps.json, LIVE METER v3). Claude Code refreshes this every second (refreshInterval 1).
//   reading the prompt:  "⏳ reading prompt 3.4s · in 41,200"
//   generating:          "▶ 84.2 tok/s · 1,234 tok"      (rate over the last 2 s, token count of this reply, both moving)
//   idle:                "last 88.4 tok/s · 1,234 tok · first token 0.5s"
//   always:              "Σ 45,678 out · 1,234,567 in"   (all tokens generated / read, cumulative, survives restarts)
//   below the 65 tok/s floor while generating: "▶ 58.1 tok/s ↓65"
// v3 (2026-12-10): never blank - tolerant JSON read (retry + last-good cache), 6 s freshness, input-token total.
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
let d = {}; try { d = JSON.parse(fs.readFileSync(0, 'utf8') || '{}'); } catch {}
let on = true; try { on = fs.readFileSync(path.join(os.homedir(), '.claude', 'cc-mode'), 'utf8').trim().toLowerCase() !== 'off'; } catch {}
const model = (d.model && (d.model.display_name || d.model.id)) || '';
const n = (x) => Math.round(Number(x) || 0).toLocaleString('en-US');
const F = process.env.OL_TPS_FILE || 'F:/backup/AI/aireb-tools/ol-tps.json';
const CACHE = path.join(os.tmpdir(), 'ol-statusline-last.json');
const FLOOR = +(process.env.OL_TPS_FLOOR || 65);
const readTps = () => {
  for (let i = 0; i < 3; i++) { try { const t = JSON.parse(fs.readFileSync(F, 'utf8')); if (t && typeof t === 'object') { try { fs.writeFileSync(CACHE, JSON.stringify(t)); } catch {} return t; } } catch {} const e = Date.now() + 15; while (Date.now() < e) {} }
  try { return JSON.parse(fs.readFileSync(CACHE, 'utf8')); } catch { return null; }
};
let meter = 'tok/s: -';
const t = readTps();
if (t) {
  const age = Date.now() - t.ts, fresh = age < 6000;
  const low = (x) => (+x > 0 && +x < FLOOR) ? ' \u2193' + FLOOR : '';
  if (fresh && t.live && t.phase === 'prefill') meter = '\u23F3 reading prompt ' + (t.wait_ms / 1000).toFixed(1) + 's' + (t.in_tokens > 0 ? ' \u00B7 in ' + n(t.in_tokens) : '');
  else if (fresh && t.live && t.phase === 'gen' && +t.tps < 0.5) meter = '\u25B6 stalled \u00B7 ' + n(t.tokens) + ' tok';
  else if (fresh && t.live && t.phase === 'gen') meter = '\u25B6 ' + (+t.tps).toFixed(1) + ' tok/s' + low(t.tps) + ' \u00B7 ' + n(t.tokens) + ' tok';
  else if (t.live && !fresh) meter = '\u26A0 meter stale ' + (age / 1000).toFixed(1) + 's';
  else if (t.last_tps > 0) meter = 'last ' + (+t.last_tps).toFixed(1) + ' tok/s' + low(t.last_tps) + ' \u00B7 ' + n(t.last_tokens) + ' tok' + (t.ttft_ms ? ' \u00B7 first token ' + (t.ttft_ms / 1000).toFixed(1) + 's' : '');
  if (t.total > 0) meter += ' \u00B7 \u03A3 ' + n(t.total) + ' out' + (t.total_in > 0 ? ' \u00B7 ' + n(t.total_in) + ' in' : '');
}
process.stdout.write('CC ' + (on ? 'on' : 'off') + (model ? ' | ' + model : '') + ' | ' + meter);
