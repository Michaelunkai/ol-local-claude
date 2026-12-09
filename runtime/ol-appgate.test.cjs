'use strict';
const test = require('node:test');
const assert = require('node:assert');
const g = require('./ol-appgate.cjs');

test('exports', () => {
  assert.deepStrictEqual(Object.keys(g).sort(), ['APP_LAW', 'doneNudge', 'isAppTask', 'rewriteCommand']);
  assert.strictEqual(typeof g.APP_LAW, 'string');
  assert.ok(g.APP_LAW.length <= 2000, 'APP_LAW too long: ' + g.APP_LAW.length);
  for (const s of ['appforge guide', 'appforge new', 'appforge verify', 'appforge install', 'VERDICT: PASS', 'DEMANDS.md', 'android-compose', 'raw adb install', 'VERDICT: INSTALLED']) {
    assert.ok(g.APP_LAW.includes(s), 'APP_LAW missing: ' + s);
  }
});

test('isAppTask true sentences', () => {
  const yes = [
    'Build me an Android app that shows my shopping list',
    'Create a web app for tracking habits',
    'make a python cli tool that converts csv to json',
    'Write a desktop app in C# to manage invoices',
    'Develop a game where a cat catches fish',
    'Install this app on my phone',
    'fix the crash in my android app',
    'Please write a Node CLI tool for renaming files',
    'create a website for my bakery',
    'build a chrome extension that blocks ads',
    'Make a GUI program with tkinter for a calculator',
    'Code a mobile app for daily reminders',
    'generate a rust program that counts lines',
    'implement a go-cli to fetch weather',
    'develop an apk that plays a quiz',
    'design a simple game in python',
    'תבנה לי אפליקציה לרשימת קניות',
    'צור משחק פשוט בפייתון',
    'התקן את האפליקציה על הטלפון שלי',
    'תתקין את המשחק במחשב',
    'בנה אתר תדמית לעסק שלי',
    'תיצור כלי שממיר קבצים',
    'Make an android-compose app that tracks water intake',
  ];
  for (const s of yes) assert.strictEqual(g.isAppTask(s), true, 'expected true: ' + s);
});

test('isAppTask false sentences', () => {
  const no = [
    'what is an app store?',
    'What is an application programming interface?',
    'list my apps',
    'show me my installed apps',
    'how many apps do I have',
    'Explain how Python decorators work',
    'write a python function that sorts a list',
    'fix this bug in the parser function',
    'git commit the changes',
    'what does this regex do',
    'rename the variable x to count',
    'מה זה אפליקציה?',
    'כמה אפליקציות יש לי',
    'אני אוהב משחקים',
    '',
    '   ',
  ];
  for (const s of no) assert.strictEqual(g.isAppTask(s), false, 'expected false: ' + s);
  assert.strictEqual(g.isAppTask(null), false);
  assert.strictEqual(g.isAppTask(42), false);
});

test('rewriteCommand: simple adb install', () => {
  assert.strictEqual(
    g.rewriteCommand('adb install app.apk'),
    'appforge install-apk "app.apk"'
  );
  assert.strictEqual(
    g.rewriteCommand('adb install -r -t build/out/app-debug.apk'),
    'appforge install-apk "build/out/app-debug.apk"'
  );
});

test('rewriteCommand: serial, adb.exe, full path, quoted windows path with spaces', () => {
  assert.strictEqual(
    g.rewriteCommand('adb -s emulator-5554 install -r app.apk'),
    'appforge install-apk "app.apk" --serial emulator-5554'
  );
  assert.strictEqual(
    g.rewriteCommand('adb.exe install "C:\\My Apps\\app-debug.apk"'),
    'appforge install-apk "C:\\My Apps\\app-debug.apk"'
  );
  assert.strictEqual(
    g.rewriteCommand('"C:\\Android\\platform-tools\\adb.exe" -d install app.apk'),
    'appforge install-apk "app.apk"'
  );
  assert.strictEqual(
    g.rewriteCommand('& "C:\\Android\\platform-tools\\adb.exe" -s ABC123 install app.apk'),
    'appforge install-apk "app.apk" --serial ABC123'
  );
  assert.strictEqual(
    g.rewriteCommand('adb -s "192.168.1.5:5555" install a.apk'),
    'appforge install-apk "a.apk" --serial 192.168.1.5:5555'
  );
});

test('rewriteCommand: install-multiple and chains', () => {
  assert.strictEqual(
    g.rewriteCommand('adb install-multiple base.apk split.apk'),
    'appforge install-apk "base.apk"'
  );
  assert.strictEqual(
    g.rewriteCommand('cd build && adb install app.apk && adb shell am start -n x/.Main'),
    'cd build && appforge install-apk "app.apk" && adb shell am start -n x/.Main'
  );
  assert.strictEqual(
    g.rewriteCommand('echo start; adb install a.apk; echo done'),
    'echo start; appforge install-apk "a.apk"; echo done'
  );
  assert.strictEqual(
    g.rewriteCommand('adb install a.apk || echo failed'),
    'appforge install-apk "a.apk" || echo failed'
  );
  assert.strictEqual(
    g.rewriteCommand('adb install a.apk 2>&1 | tee log.txt'),
    'appforge install-apk "a.apk" 2>&1 | tee log.txt'
  );
});

test('rewriteCommand: must NOT touch other adb or package commands', () => {
  assert.strictEqual(g.rewriteCommand('adb shell pm install /data/local/tmp/a.apk'), null);
  assert.strictEqual(g.rewriteCommand('adb uninstall com.example.app'), null);
  assert.strictEqual(g.rewriteCommand('adb devices'), null);
  assert.strictEqual(g.rewriteCommand('pip install requests'), null);
  assert.strictEqual(g.rewriteCommand('npm install express'), null);
  assert.strictEqual(g.rewriteCommand('winget install Git.Git'), null);
  assert.strictEqual(g.rewriteCommand('echo "adb install a.apk"'), null);
  assert.strictEqual(g.rewriteCommand('adb install'), null);
  assert.strictEqual(g.rewriteCommand(''), null);
  assert.strictEqual(g.rewriteCommand(null), null);
});

test('rewriteCommand: already gated commands return null', () => {
  assert.strictEqual(g.rewriteCommand('appforge install-apk "a.apk"'), null);
  assert.strictEqual(g.rewriteCommand('appforge install .'), null);
  assert.strictEqual(
    g.rewriteCommand('python F:/backup/AI/aireb-tools/appforge/appforge.py install-apk a.apk'),
    null
  );
  assert.strictEqual(g.rewriteCommand('cd F:/backup/AI/aireb-tools/appforge && appforge verify'), null);
});

test('rewriteCommand: gradlew installDebug / installRelease', () => {
  assert.strictEqual(
    g.rewriteCommand('gradlew.bat installDebug'),
    'gradlew.bat assembleDebug && appforge install .'
  );
  assert.strictEqual(
    g.rewriteCommand('./gradlew :app:installRelease --info'),
    './gradlew :app:assembleRelease --info && appforge install .'
  );
  assert.strictEqual(
    g.rewriteCommand('cd app && .\\gradlew.bat clean installDebug'),
    'cd app && .\\gradlew.bat clean assembleDebug && appforge install .'
  );
  assert.strictEqual(g.rewriteCommand('gradlew.bat assembleDebug'), null);
  assert.strictEqual(g.rewriteCommand('gradlew.bat test'), null);
});

test('rewriteCommand: Hebrew and quoted separators inside strings are kept', () => {
  assert.strictEqual(
    g.rewriteCommand('echo "a && b" && adb install x.apk'),
    'echo "a && b" && appforge install-apk "x.apk"'
  );
  assert.strictEqual(
    g.rewriteCommand('echo שלום && adb install "C:\\בדיקה\\app.apk"'),
    'echo שלום && appforge install-apk "C:\\בדיקה\\app.apk"'
  );
});

test('doneNudge: null for non-app tasks and missing assistant turn', () => {
  assert.strictEqual(g.doneNudge([{ role: 'user', content: 'list my apps' }, { role: 'assistant', content: 'done' }]), null);
  assert.strictEqual(g.doneNudge([{ role: 'user', content: 'build an app' }]), null);
  assert.strictEqual(g.doneNudge([]), null);
  assert.strictEqual(g.doneNudge(null), null);
});

test('doneNudge: ending turn without verdict returns nudge with next command', () => {
  const msgs = [
    { role: 'user', content: 'Build an Android app that shows a todo list and install it on my phone' },
    { role: 'assistant', content: [{ type: 'text', text: 'Done! The app is ready.' }] },
  ];
  const n = g.doneNudge(msgs);
  assert.ok(typeof n === 'string');
  assert.ok(n.startsWith('[appforge-gate]'));
  assert.ok(n.includes('appforge kinds'));
  assert.ok(n.includes('VERDICT: INSTALLED + VERIFIED'));
});

test('doneNudge: tool_use in last assistant message means not ending turn', () => {
  const msgs = [
    { role: 'user', content: 'create a python cli tool' },
    { role: 'assistant', content: [{ type: 'tool_use', name: 'Bash', input: { command: 'appforge new python-cli "T"' } }] },
  ];
  assert.strictEqual(g.doneNudge(msgs), null);
});

test('doneNudge: PASS satisfies non-install task; install task needs INSTALLED + VERIFIED', () => {
  const pass = [
    { role: 'user', content: 'create a python cli tool that adds numbers' },
    { role: 'assistant', content: [{ type: 'tool_use', name: 'Bash', input: { command: 'appforge new python-cli "Adder"' } }] },
    { role: 'user', content: [{ type: 'tool_result', content: 'created' }] },
    { role: 'assistant', content: [{ type: 'tool_use', name: 'Bash', input: { command: 'appforge verify' } }] },
    { role: 'user', content: [{ type: 'tool_result', content: 'VERDICT: PASS  (python-cli)' }] },
    { role: 'assistant', content: [{ type: 'text', text: 'DONE' }] },
  ];
  assert.strictEqual(g.doneNudge(pass), null);

  const installReq = pass.map((m, i) => (i === 0 ? { role: 'user', content: 'create a python cli tool and install it on my PC' } : m));
  const n = g.doneNudge(installReq);
  assert.ok(n && n.includes('appforge install'), 'expected install nudge');
  assert.ok(n.includes('VERDICT: INSTALLED + VERIFIED'));

  const installed = installReq.concat([
    { role: 'assistant', content: [{ type: 'tool_use', name: 'Bash', input: { command: 'appforge install' } }] },
    { role: 'user', content: [{ type: 'tool_result', content: 'VERDICT: INSTALLED + VERIFIED (python-cli) C:/x/app.exe' }] },
    { role: 'assistant', content: 'DONE' },
  ]);
  assert.strictEqual(g.doneNudge(installed), null);
});

test('doneNudge: FAIL newer than PASS keeps the nudge and points to verify', () => {
  const msgs = [
    { role: 'user', content: 'make a web app for notes' },
    { role: 'assistant', content: [{ type: 'tool_use', name: 'Bash', input: { command: 'appforge new web-app "Notes"' } }] },
    { role: 'user', content: [{ type: 'tool_result', content: 'VERDICT: PASS (web-app)' }] },
    { role: 'assistant', content: [{ type: 'tool_use', name: 'Bash', input: { command: 'appforge verify' } }] },
    { role: 'user', content: [{ type: 'tool_result', content: 'VERDICT: FAIL - demand not met: Adds a note' }] },
    { role: 'assistant', content: 'All done!' },
  ];
  const n = g.doneNudge(msgs);
  assert.ok(n && n.includes('appforge verify'), 'expected verify nudge');
  const fixed = msgs.slice(0, 5).concat([
    { role: 'assistant', content: [{ type: 'tool_use', name: 'Bash', input: { command: 'appforge verify' } }] },
    { role: 'user', content: [{ type: 'tool_result', content: 'VERDICT: PASS (web-app)' }] },
    { role: 'assistant', content: 'DONE' },
  ]);
  assert.strictEqual(g.doneNudge(fixed), null);
});

test('doneNudge: install refused keeps nudge; no appforge new yet points to guide/new', () => {
  const msgs = [
    { role: 'user', content: 'develop an apk quiz app for my android phone' },
    { role: 'assistant', content: [{ type: 'tool_use', name: 'Bash', input: { command: 'adb install q.apk' } }] },
    { role: 'user', content: [{ type: 'tool_result', content: 'INSTALL REFUSED: the APK is empty/broken' }] },
    { role: 'assistant', content: 'Installed it.' },
  ];
  const n = g.doneNudge(msgs);
  assert.ok(n && n.includes('appforge kinds'), 'expected kinds/new nudge');
  assert.ok(n.includes('appforge new'));
});

test('doneNudge: stops after 3 gate nudges', () => {
  const base = [
    { role: 'user', content: 'create a rust-cli tool' },
    { role: 'assistant', content: 'ok' },
  ];
  assert.ok(g.doneNudge(base));
  const with2 = base.concat([
    { role: 'user', content: '[appforge-gate] NOT DONE 1' },
    { role: 'assistant', content: 'ok' },
    { role: 'user', content: '[appforge-gate] NOT DONE 2' },
    { role: 'assistant', content: 'ok' },
  ]);
  assert.ok(g.doneNudge(with2), 'still nudging at 2');
  const with3 = with2.concat([
    { role: 'user', content: [{ type: 'text', text: '[appforge-gate] NOT DONE 3' }] },
    { role: 'assistant', content: 'ok' },
  ]);
  assert.strictEqual(g.doneNudge(with3), null);
});

test('doneNudge: Hebrew install task requires INSTALLED + VERIFIED', () => {
  const msgs = [
    { role: 'user', content: 'תבנה לי אפליקציה ותתקין אותה בטלפון' },
    { role: 'assistant', content: [{ type: 'tool_result', content: 'x' }] },
    { role: 'user', content: [{ type: 'tool_result', content: 'VERDICT: PASS (android-compose)' }] },
    { role: 'assistant', content: 'סיימתי' },
  ];
  const n = g.doneNudge(msgs);
  assert.ok(n && n.includes('VERDICT: INSTALLED + VERIFIED'));
});
