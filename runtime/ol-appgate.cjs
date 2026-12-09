'use strict';
// ol-appgate: pure helpers that stop the local `ool` model from calling an app done
// without appforge verification. Dependency-free CommonJS. Exports: APP_LAW, isAppTask,
// rewriteCommand, doneNudge.

const APP_LAW = `APP LAW (appforge): an app is DONE only when REAL, VERIFIED and, if the user wants it on a device or PC, INSTALLED.
1. FIRST run \`appforge plan "<the user request, word for word>"\` - it picks the kind and drafts DEMANDS.md. Then \`appforge guide <kind>\`. Kinds: android-webview, android-compose, android-java, flutter-app, python-gui, python-qt, python-game, dotnet-winforms, dotnet-wpf, electron-app, java-gui, web-app, web-react, web-game, python-web, node-server, python-cli, node-cli, rust-cli, go-cli, cpp-cmake, java-cli, dotnet-console, ps-module.
2. \`appforge new <kind> "<Name>"\` (a known-good project that builds; it gets an app icon).
3. DEMANDS.md: one line per user requirement with a machine check, e.g. \`- [ ] Adds a task | flow: tap "Add"; type "Milk"; tap "Save"; expect "Milk"\` or \`- [ ] Converts | run: "unitconv km 10" => "6.21"\`. Replace every <placeholder>. Every explicit user detail is a demand.
4. Implement EVERY demand with real screens, data and logic (copy-ready code: \`appforge snippets <topic>\`). No placeholder text, Hello World, TODO, empty screen or fake output.
5. \`appforge verify\` until VERDICT: PASS. Read each FAIL and its HINT lines (\`appforge explain <log>\` for any build error), fix, run again. Never skip or fake a check. Apply \`appforge polish\` advice for a professional result.
6. Then \`appforge install\` (phone: installs, launches, reads the real screen, rolls back if broken; PC: installs and checks the installed copy). Never raw adb install / gradlew installDebug. \`appforge release\` makes a signed APK or a Windows setup.exe.
7. Report DONE only with the real VERDICT lines (VERDICT: PASS / VERDICT: INSTALLED + VERIFIED) and the installed path or package name. Otherwise say exactly what is NOT done.`;

// ---------------------------------------------------------------- isAppTask
const EN_VERB = /\b(create|build|make|write|develop|code|program|implement|install|fix|generate|design|deploy|ship|set ?up|port|update|repair|debug|publish)\b/i;
const EN_NOUN = /\b(apps?|applications?|apks?|games?|programs?|tools?|websites?|web ?apps?|gui|desktop apps?|mobile apps?|android|phone apps?|extensions?|cli|software|webpages?)\b/i;
const HE_VERB = ['בנה', 'תבנה', 'בנו', 'צור', 'תיצור', 'צרי', 'התקן', 'תתקין', 'התקין', 'כתוב', 'תכתוב', 'פתח', 'תפתח', 'תקן', 'תתקן', 'לבנות', 'ליצור', 'להתקין', 'לכתוב', 'לפתח', 'לתקן'];
const HE_NOUN = ['אפליקציה', 'אפליקציית', 'אפליקציות', 'משחק', 'משחקים', 'תוכנה', 'תוכנית', 'כלי', 'אתר', 'אתר אינטרנט', 'אפק'];
const HE_VERB_RE = new RegExp(`(^|[\\s"'(,.!?])(${HE_VERB.join('|')})(?=$|[\\s"'),.!?])`);
const HE_NOUN_RE = new RegExp(`(${HE_NOUN.join('|')})`);
const WH_QUESTION = /^\s*(what|which|who|why|when|where)(\W|$)/i;

function isAppTask(text) {
  if (typeof text !== 'string') return false;
  const t = text.trim();
  if (!t) return false;
  if (WH_QUESTION.test(t) && t.endsWith('?')) return false;
  if (/\bapp store\b/i.test(t) && !EN_VERB.test(t)) return false;
  // a file name like app.py / game.js / tool.ps1 is not an app to deliver (bug fix in an existing file)
  const t2 = t.replace(/\b[\w.-]*\.(py|pyw|js|mjs|cjs|ts|tsx|kt|java|cs|rs|go|cpp|c|h|ps1|sh|html|css|json|xml|gradle|kts|md|txt)\b/gi, ' ');
  // "I want/need an app ...", "an app that/to/for ..." = a request for an app even without a build verb
  if (/\b(i (want|need|would like)|give me|get me|i'?d like)\b[^.?!]{0,40}\b(an? |the )?(app|application|apk|game|program|tool|website)s?\b/i.test(t2)) return true;
  const en = EN_VERB.test(t2) && EN_NOUN.test(t2);
  const he = HE_VERB_RE.test(t) && HE_NOUN_RE.test(t);
  return en || he;
}

// ---------------------------------------------------------------- shell parsing
// Split on unquoted &&, ||, ;, |, newline. Keeps each separator so the command can be rebuilt.
function splitSegments(cmd) {
  const parts = [];
  let cur = '';
  let q = null;
  let i = 0;
  while (i < cmd.length) {
    const c = cmd[i];
    if (q) {
      cur += c;
      if (c === q) q = null;
      i++;
      continue;
    }
    if (c === '"' || c === "'") {
      q = c;
      cur += c;
      i++;
      continue;
    }
    const two = cmd.substr(i, 2);
    if (two === '&&' || two === '||') {
      parts.push({ text: cur, sep: two });
      cur = '';
      i += 2;
      continue;
    }
    if (c === ';' || c === '|' || c === '\n') {
      parts.push({ text: cur, sep: c });
      cur = '';
      i++;
      continue;
    }
    cur += c;
    i++;
  }
  parts.push({ text: cur, sep: '' });
  return parts;
}

// Words with raw text (quotes kept) and value (quotes stripped).
function words(seg) {
  const out = [];
  let raw = '';
  let val = '';
  let q = null;
  let has = false;
  for (const c of seg) {
    if (q) {
      raw += c;
      if (c === q) q = null;
      else val += c;
      continue;
    }
    if (c === '"' || c === "'") {
      q = c;
      raw += c;
      has = true;
      continue;
    }
    if (/\s/.test(c)) {
      if (has) out.push({ raw, value: val });
      raw = '';
      val = '';
      has = false;
      continue;
    }
    raw += c;
    val += c;
    has = true;
  }
  if (has) out.push({ raw, value: val });
  return out;
}

function baseName(v) {
  return v.replace(/\\/g, '/').split('/').pop().toLowerCase();
}

const ADB_GLOBAL_WITH_ARG = new Set(['-s', '-t', '-H', '-P']);

// adb [-s SERIAL] [-t N] ... install|install-multiple ... <x.apk>  ->  appforge install-apk
function adbInstallSegment(ws) {
  let i = ws[0] && ws[0].value === '&' ? 1 : 0; // PowerShell call operator
  if (!ws[i] || !/^adb(\.exe)?$/i.test(baseName(ws[i].value))) return null;
  i++;
  let serial = null;
  while (i < ws.length && ws[i].value.startsWith('-')) {
    const f = ws[i].value;
    if (f === '-s' && ws[i + 1]) serial = ws[i + 1].value;
    i += ADB_GLOBAL_WITH_ARG.has(f) ? 2 : 1;
  }
  const sub = ws[i];
  if (!sub || !/^install(-multiple)?$/.test(sub.value)) return null;
  const rest = ws.slice(i + 1);
  const apkWord = rest.find((w) => /\.apk$/i.test(w.value));
  if (!apkWord || apkWord.value.includes('"')) return null;
  const tail = rest.filter((w) => /^\d*>/.test(w.value)).map((w) => w.raw);
  let out = `appforge install-apk "${apkWord.value}"`;
  if (serial) out += ` --serial ${/^[\w.:-]+$/.test(serial) ? serial : `"${serial}"`}`;
  if (tail.length) out += ' ' + tail.join(' ');
  return out;
}

// gradlew installDebug|installRelease  ->  gradlew assembleX && appforge install .
function gradleSegment(ws) {
  let i = 0;
  if (ws[0] && ws[0].value === '&') i = 1;
  if (!ws[i] || !/^gradlew(\.bat)?$/i.test(baseName(ws[i].value))) return null;
  let changed = false;
  const outWords = [];
  ws.forEach((w, k) => {
    if (k > i && /(^|:)install(Debug|Release)$/.test(w.value)) {
      changed = true;
      outWords.push(w.value.replace(/install(Debug|Release)$/, 'assemble$1'));
    } else {
      outWords.push(w.raw);
    }
  });
  if (!changed) return null;
  return outWords.join(' ') + ' && appforge install .';
}

function invokesAppforge(parts) {
  return parts.some((p) => {
    const ws = words(p.text);
    if (!ws.length) return false;
    if (/^appforge(\.py|\.exe)?$/i.test(baseName(ws[0].value))) return true;
    return /^python(3)?(\.exe)?$/i.test(baseName(ws[0].value)) && ws[1] && /^appforge\.py$/i.test(baseName(ws[1].value));
  });
}

// Returns the rewritten command, or null when nothing needs rewriting.
function rewriteCommand(cmd) {
  if (typeof cmd !== 'string' || !cmd.trim()) return null;
  const parts = splitSegments(cmd);
  if (invokesAppforge(parts)) return null;
  let changed = false;
  const out = parts.map((p) => {
    const ws = words(p.text);
    const lead = p.text.match(/^\s*/)[0];
    const trail = p.text.match(/\s*$/)[0];
    const rep = ws.length ? (adbInstallSegment(ws) ?? gradleSegment(ws)) : null;
    if (rep == null) return p.text + p.sep;
    changed = true;
    return lead + rep + trail + p.sep;
  });
  return changed ? out.join('') : null;
}

// ---------------------------------------------------------------- doneNudge
const RE_PASS = /VERDICT: PASS/;
const RE_INSTALLED = /VERDICT: INSTALLED \+ VERIFIED/;
const RE_FAIL = /VERDICT: FAIL|INSTALL REFUSED|VERDICT: INSTALL FAIL/;
const GATE_PREFIX = '[appforge-gate]';
const MAX_NUDGES = 3;

function textOf(content) {
  if (typeof content === 'string') return content;
  if (!Array.isArray(content)) return '';
  return content
    .filter((b) => b && b.type === 'text')
    .map((b) => b.text || '')
    .join('\n');
}

function resultText(block) {
  const c = block.content;
  if (typeof c === 'string') return c;
  if (!Array.isArray(c)) return '';
  return c.map((b) => (typeof b === 'string' ? b : (b && b.text) || '')).join('\n');
}

function doneNudge(messages) {
  if (!Array.isArray(messages) || !messages.length) return null;
  const firstUser = messages.find((m) => m && m.role === 'user');
  if (!firstUser) return null;
  const firstText = textOf(firstUser.content);
  if (!isAppTask(firstText)) return null;

  const nudges = messages.filter(
    (m) => m && m.role === 'user' && textOf(m.content).trimStart().startsWith(GATE_PREFIX)
  ).length;
  if (nudges >= MAX_NUDGES) return null;

  let lastA = -1;
  for (let i = messages.length - 1; i >= 0; i--) {
    if (messages[i] && messages[i].role === 'assistant') {
      lastA = i;
      break;
    }
  }
  if (lastA < 0) return null;
  const lastBlocks = Array.isArray(messages[lastA].content) ? messages[lastA].content : [];
  if (lastBlocks.some((b) => b && b.type === 'tool_use')) return null;

  const installReq = /install|phone|android|apk|התקנ|תתקין|טלפון|אנדרואיד/i.test(firstText);
  let pos = 0;
  let lastOk = -1;
  let lastPass = -1;
  let lastFail = -1;
  let sawNew = false;
  for (const m of messages) {
    if (!m || !Array.isArray(m.content)) continue;
    for (const b of m.content) {
      if (!b) continue;
      if (b.type === 'tool_use') {
        const cmd = (b.input && (b.input.command || b.input.cmd)) || '';
        if (typeof cmd === 'string' && /appforge\s+new\b/.test(cmd)) sawNew = true;
      } else if (b.type === 'tool_result') {
        pos++;
        const t = resultText(b);
        if (RE_FAIL.test(t)) lastFail = pos;
        if (RE_PASS.test(t)) lastPass = pos;
        if (installReq ? RE_INSTALLED.test(t) : RE_PASS.test(t) || RE_INSTALLED.test(t)) lastOk = pos;
      }
    }
  }
  if (lastOk >= 0 && lastOk > lastFail) return null;

  let next;
  if (!sawNew) {
    next = 'appforge kinds, then appforge guide <kind>, then appforge new <kind> "<Name>", then write DEMANDS.md';
  } else if (lastPass < 0 || lastFail > lastPass) {
    next = 'appforge verify (fix every FAIL line first, then run it again)';
  } else {
    next = 'appforge install';
  }
  const need = installReq ? 'VERDICT: INSTALLED + VERIFIED' : 'VERDICT: PASS';
  return (
    `${GATE_PREFIX} NOT DONE. The app task has no ${need} line yet. Do not report DONE.\n` +
    `Next command: ${next}\n` +
    `Report DONE only after the real output shows ${need}, with the installed path or package name.`
  );
}

module.exports = { APP_LAW, isAppTask, rewriteCommand, doneNudge };
