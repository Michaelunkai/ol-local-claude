// claude-trust-seed.cjs <folder> - marks <folder> trusted in ~/.claude.json (projects[<path>].hasTrustDialogAccepted)
// so a local-lane launch never stops on the workspace trust dialog. Only writes when the flag is missing; atomic rename;
// silent no-op on any error (never blocks a lane). Restored 2026-12-14 after the F:\backup data loss.
const fs = require('fs'), path = require('path'), os = require('os');
try {
  const dir = path.resolve(process.argv[2] || process.cwd()).replace(/\\/g, '/');
  const cfgDir = process.env.CLAUDE_CONFIG_DIR || os.homedir();
  const f = path.join(cfgDir, '.claude.json');
  if (!fs.existsSync(f)) process.exit(0);
  const txt = fs.readFileSync(f, 'utf8');
  const j = JSON.parse(txt);
  j.projects = j.projects || {};
  const key = Object.keys(j.projects).find(k => k === dir) || dir;
  const p = j.projects[key] = j.projects[key] || {};
  if (p.hasTrustDialogAccepted === true) process.exit(0);
  p.hasTrustDialogAccepted = true;
  const tmp = f + '.trust-' + process.pid + '.tmp';
  fs.writeFileSync(tmp, JSON.stringify(j, null, 2));
  fs.renameSync(tmp, f);
} catch (e) { /* never block a launch */ }
