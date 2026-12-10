'use strict';
const test = require('node:test'); const assert = require('node:assert');
const g = require('../../docs/candidates/guards.cjs');
test('psPosixDrive rewrites /f/ inside powershell -Command', () => {
  assert.strictEqual(g.psPosixDrive("powershell -NoProfile -Command \"Get-Content /f/x/a.txt\""), "powershell -NoProfile -Command \"Get-Content F:/x/a.txt\"");
});
test('psPosixDrive leaves non-powershell commands alone', () => {
  assert.strictEqual(g.psPosixDrive('cd /f/x && ls'), 'cd /f/x && ls');
});
test('bashBackslashPath converts plain backslash paths', () => {
  assert.strictEqual(g.bashBackslashPath('ls build\\out\\app.apk'), 'ls build/out/app.apk');
});
test('bashBackslashPath keeps escapes in grep-like args', () => {
  assert.strictEqual(g.bashBackslashPath("grep -n '\\n' f"), "grep -n '\\n' f");
});
test('heredocUnclosed detects missing terminator', () => {
  assert.strictEqual(g.heredocUnclosed("python3 - <<'EOF'\nprint(1)\n").ok, false);
});
test('heredocUnclosed passes closed heredoc', () => {
  assert.strictEqual(g.heredocUnclosed("python3 - <<'EOF'\nprint(1)\nEOF\n").ok, true);
});
