# appforge CONTRACT (read fully before writing code)

appforge = the toolkit the LOCAL model (`ool` lane, Qwen 35B on llama.cpp) calls from its Bash tool to
build REAL apps in any language and install them ONLY after every user demand is verified.
Root: `F:/backup/AI/aireb-tools/appforge/`. Python 3.13 stdlib only unless stated. Windows 11.
Entry: `python F:/backup/AI/aireb-tools/appforge/appforge.py <cmd>` (read appforge.py + common.py first).

Failure this fixes: the local model built + installed an Android app that showed NOTHING (empty screen).
So every check must catch empty/placeholder/crashing apps and print an ACTIONABLE report the local
model can act on (what failed, which file, what to do next). Messages short, plain English.

## Kind module protocol: `kinds/<snake_name>.py`
```python
from common import Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir, count_tests_in_output, tail
KIND = "python-cli"            # kebab id, also the templates/<KIND>/ folder name
DESCRIPTION = "one line"
LANGUAGES = ["python"]
GUIDE = """short playbook for the local model: layout, how to add screens/commands, test style, pitfalls"""
def detect(d: Path) -> int            # 0 = not mine, higher = more confident (e.g. 50 for marker file)
def scaffold(name: str, d: Path, opts: dict) -> Result   # substitute_tree(TEMPLATES/KIND, d, names(name))
def build(d: Path, opts: dict) -> Result                 # artifacts = [built files]; log = tail(output)
def test(d: Path, opts: dict) -> Result                  # MUST fail if 0 tests ran (details["tests"]=n)
def smoke(d: Path, opts: dict, build_res: Result) -> Result
    # ACTUALLY RUN the built app headless/briefly and capture what a user would see.
    # details["stdout"] = program output; details["texts"] = list of visible UI strings (GUI apps);
    # details["screenshot"] = path (optional). FAIL if output/UI is empty or the app crashes.
def install(d: Path, opts: dict, build_res: Result) -> Result   # real install for the platform
def post_install(d: Path, opts: dict) -> Result    # run the INSTALLED copy, same evidence keys as smoke
def rollback(d: Path, opts: dict) -> Result        # undo a failed install (optional)
def smells(d: Path) -> Result                      # optional kind-specific empty-app detection
```
Every function returns `Result(ok, summary, log, artifacts, details)` and NEVER raises.
Use `run(cmd_list, cwd=d, timeout=...)` -> `(rc, output)`; it uses `tool_env()` (JAVA_HOME,
ANDROID_HOME, GRADLE_USER_HOME, go/rust/mingw/dotnet on PATH). Never pop up console windows.

## Template rule: `templates/<KIND>/`
Tokens replaced in file text AND path names: `__APP_NAME__` (display), `__APP_SLUG__` (kebab),
`__APP_IDENT__` (lowercase alnum), `__APP_CLASS__` (PascalCase), `__APP_PKG__` (com.appforge.ident),
`__APP_PKG_PATH__` (com/appforge/ident). The template must build, pass its tests and smoke OUT OF THE
BOX, show a REAL starter screen/output (not "Hello World"), include >=2 real tests, and a README.md
section "How to extend". Must NOT contain the words "Hello World", "TODO", "Lorem".

## Evidence + DEMANDS.md
`smoke`/`post_install` details feed `demands.check(d, evidence)`. DEMANDS.md lines:
```
- [ ] Shows the task list title | ui: "My Tasks"
- [ ] Adds a task | flow: tap "Add"; type "Milk"; tap "Save"; expect "Milk"
- [ ] CLI sums numbers | run: "python -m calc 2 3" => "^5$"
- [ ] Prints a greeting | out: "Welcome"
- [ ] Writes report | file: "out/report.txt"
- [ ] Looks dark | manual proof: theme colors set in ui/Theme.kt
```
evidence keys: `stdout` (str), `texts` (list[str]), `screenshot` (str), `serial`, `package`,
`installed` (bool), `artifacts` (list[str]), `flow_runner` (callable or None).

## Shared modules (one owner each; others import, never edit)
- `common.py` (owner: lead) - helpers above. `appforge.py` (owner: lead) - CLI dispatcher.
- `android_device.py`, `apk_inspect.py`, `demands.py`, `smells.py`, `toolchains.py`,
  `win_install.py`, `ol-appgate.cjs` - see each agent brief.
- Android kinds call `android_device.install_and_check(apk, serial, package=None) -> Result` and
  `android_device.rollback(details, serial) -> Result`; `apk_inspect.inspect(apk) -> Result`.
- Windows GUI kinds call `win_install.install_app(name, src_dir, exe_rel, kind) -> Result`,
  `win_install.uninstall_app(name) -> Result`, `win_install.gui_texts(pid_or_exe, title_re=None,
  wait=8) -> list[str]` (visible window texts via pywinauto UIA).

## Rules for every agent
- Touch ONLY the files/folders in your brief. Others work in parallel on other files.
- Prove your work: run the exact test command in your brief; paste its real last lines in your report.
- Android test packages: `com.appforge.<ident>`; uninstall what you installed on the phone when done.
- No secrets in output. No popups. No global env changes. No edits to appforge.py/common.py
  (if you need a helper, put it in your own module and say so in your report).
- Report (<= 15 lines): files written, test command + real result lines, known gaps.
