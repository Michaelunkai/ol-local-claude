// ol status line = the user's normal one (cc-statusline.mjs: "CC on|off | model") + the local model's LIVE meter,
// written every 250 ms by ol-shim (ol-tps.json, LIVE METER v2). Claude Code refreshes this every second (refreshInterval 1).
//   reading the prompt:  "⏳ reading prompt 3.4s"
//   generating:          "▶ 84.2 tok/s · 1,234 tok"      (rate over the last 2 s, token count of this reply, both moving)
//   idle:                "last 88.4 tok/s · 1,234 tok · first token 0.5s"
//   always:              "Σ 45,678 tok"                  (all tokens generated this ol session)
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
let d = {}; try { d = JSON.parse(fs.readFileSync(0, 'utf8') || '{}'); } catch {}
let on = true; try { on = fs.readFileSync(path.join(os.homedir(), '.claude', 'cc-mode'), 'utf8').trim().toLowerCase() !== 'off'; } catch {}
const model = (d.model && (d.model.display_name || d.model.id)) || '';
const n = (x) => Math.round(Number(x) || 0).toLocaleString('en-US');
let meter = 'tok/s: -';
try {
  const t = JSON.parse(fs.readFileSync(process.env.OL_TPS_FILE || 'F:/backup/AI/aireb-tools/ol-tps.json', 'utf8'));
  const fresh = (Date.now() - t.ts) < 2500;
  if (fresh && t.live && t.phase === 'prefill') meter = '\u23F3 reading prompt ' + (t.wait_ms / 1000).toFixed(1) + 's';
  else if (fresh && t.live && t.phase === 'gen' && +t.tps < 0.5) meter = '\u25B6 stalled \u00B7 ' + n(t.tokens) + ' tok';   // no token in the last 2 s: say so, never a silent 0.0
  else if (fresh && t.live && t.phase === 'gen') meter = '\u25B6 ' + (+t.tps).toFixed(1) + ' tok/s \u00B7 ' + n(t.tokens) + ' tok';
  else if (t.live && !fresh) meter = '\u26A0 meter stale ' + ((Date.now() - t.ts) / 1000).toFixed(1) + 's';   // shim meter not updating while a request is live
  else if (t.last_tps > 0) meter = 'last ' + (+t.last_tps).toFixed(1) + ' tok/s \u00B7 ' + n(t.last_tokens) + ' tok' + (t.ttft_ms ? ' \u00B7 first token ' + (t.ttft_ms / 1000).toFixed(1) + 's' : '');
  if (t.total > 0) meter += ' \u00B7 \u03A3 ' + n(t.total) + ' tok';
} catch {}
process.stdout.write('CC ' + (on ? 'on' : 'off') + (model ? ' | ' + model : '') + ' | ' + meter);
