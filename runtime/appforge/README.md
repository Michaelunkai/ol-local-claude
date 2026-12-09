# appforge — the app-building toolkit of the `ool` local model lane

`ool` (local Qwen on llama.cpp, driven by Claude Code) builds and installs apps through this CLI.
An app counts as DONE only when it is real, verified against the user's demands, and (if asked) installed.

Entry: `appforge <cmd>` (wrappers in `C:\Users\Admin\.local\bin\appforge(.cmd)`), source `appforge.py`.

| Command | What it does |
|---|---|
| `appforge plan "<request>"` | picks the best kind + drafts DEMANDS.md (planner.py) |
| `appforge kinds` / `guide <kind>` | 24 kinds + per-kind playbook |
| `appforge new <kind> "<Name>"` | known-good project that builds, with generated icons (assets.py) |
| `appforge verify [dir]` | toolchain → smells → build → tests (0 tests = FAIL) → run/smoke (real screen/output) → polish advice → DEMANDS checks → stamp |
| `appforge install [dir]` | refuses unless verify PASS for the current sources; installs, runs the installed copy, re-checks demands, rolls back on failure |
| `appforge install-apk <apk>` | gated raw APK install (apk_inspect + phone screen check + rollback) |
| `appforge release [dir]` | signed release APK/AAB (android_release.py) or portable zip + Inno Setup setup.exe (win_package.py) |
| `appforge snippets [topic]` | copy-ready code recipes (snippets/android, desktop, web, cli) |
| `appforge explain <log>` | fix hints for build/compile errors (errors.py; also auto `HINT:` lines on every FAIL) |
| `appforge polish [dir]` | professional-quality advice, never blocks |
| `appforge demands [dir]` / `doctor [--fix]` / `detect` | re-check demands / toolchains / kind |

Kinds: android-webview, android-compose, android-java, flutter-app, python-gui, python-qt, python-game,
dotnet-winforms, dotnet-wpf, electron-app, java-gui, web-app, web-react, web-game, python-web, node-server,
python-cli, node-cli, rust-cli, go-cli, cpp-cmake, java-cli, dotnet-console, ps-module.

## DEMANDS.md
`- [ ] <requirement> | ui: "text" | out: "regex" | run: "cmd" => "regex" | file: "path" | flow: tap "X"; type "Y"; expect "Z" | manual proof: <file>`
Missing file / zero demands / unfilled `<placeholder>` = FAIL. `run:` checks run in a throwaway HOME/APPDATA sandbox.
Android `ui:`/`flow:` are PENDING at verify and must PASS on the phone at install.

## Modules
common.py (env/toolchain paths, run, stamps) · demands.py · smells.py (empty/placeholder/stub detection) ·
apk_inspect.py (APK static check: launcher must set UI in APP code) · android_device.py (pick phone, unlock wait,
install/backup/rollback, launch, uiautomator screen read, crash root cause, flows) · win_install.py (Programs dir,
Start Menu/Desktop shortcuts, HKCU uninstall entry, PATH shims, UIA texts, GUI smoke) · toolchains.py · planner.py ·
errors.py · assets.py · polish.py · android_release.py · win_package.py · kinds/*.py + templates/<kind>/.

## ool integration
- `F:\backup\AI\aireb-tools\ol-appgate.cjs`: APP_LAW (system addendum for app tasks), isAppTask, rewriteCommand
  (raw `adb install` / `gradlew installDebug` → `appforge install-apk` / `appforge install .`), doneNudge
  (no "done" without a VERDICT line). Wired into `ol-shim.cjs` (grep APPGATE; off with OL_SHIM_APPGATE=0).
- `F:\backup\AI\AI-Rebuild\aireb-lanes.ps1`: APPS rule in the lane system prompt.

## Tests
`python -m unittest discover -s tests` (unit) · `python selftest.py [kinds] [--install]` (scaffold+verify matrix) ·
`node tests/shim_gate_harness.cjs` (+ `HARNESS_THINKING=off`) · `node --test ../ol-appgate.test.cjs`.
Never test against the live ool ports or the user's phone without asking.
