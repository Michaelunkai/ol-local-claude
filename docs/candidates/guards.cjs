// Candidate Bash-tool guards (scratch only, not wired into ol-shim.cjs).
'use strict';
// 1. POSIX drive path (/f/x) inside a powershell -Command string -> F:/x (PowerShell cannot resolve /f/).
function psPosixDrive(cmd) {
  if (!/^\s*(?:powershell|pwsh)(?:\.exe)?\b/i.test(cmd)) return cmd;
  return cmd.replace(/(^|[\s'"(=])\/([a-zA-Z])\/(?=[^\s'"]|$)/g, (m, pre, d) => pre + d.toUpperCase() + ':/');
}
// 2. Unquoted backslash path in bash (build\out\x.apk) -> build/out/x.apk. Git Bash eats the backslashes.
//    Only plain word tokens: no quotes, no $, no escape letters like \n \t \d \s \w.
function bashBackslashPath(cmd) {
  if (/^\s*(?:powershell|pwsh|cmd)\b/i.test(cmd)) return cmd;
  return cmd.replace(/(^|\s)([A-Za-z0-9_.-]+(?:\\[A-Za-z0-9_.-]{2,})+)(?=\s|$)/g,
    (m, pre, tok) => pre + tok.replace(/\\/g, '/'));
}
// 3. Heredoc opened but terminator line missing -> "unexpected EOF". Return a guard result instead of running.
function heredocUnclosed(cmd) {
  const re = /<<-?\s*(['"]?)([A-Za-z_][A-Za-z0-9_]*)\1/g; let m;
  while ((m = re.exec(cmd))) {
    const tag = m[2]; const rest = cmd.slice(m.index + m[0].length).split(/\r?\n/).slice(1);
    if (!rest.some((l) => l.replace(/^\t+/, '') === tag)) return { tag, ok: false };
  }
  return { ok: true };
}
module.exports = { psPosixDrive, bashBackslashPath, heredocUnclosed };
