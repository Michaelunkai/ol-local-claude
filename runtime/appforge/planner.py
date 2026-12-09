"""planner - deterministic (no LLM) request -> best app kind + DEMANDS.md draft.

plan(text, d, kinds) -> Result(ok, summary, log, details={"kind", "demands", "name"})
  text   the user's raw request (EN or HE)
  d      project dir: DEMANDS.md is created or appended (existing lines are never removed),
         or None: draft only, nothing written
  kinds  names of the installed kinds; only these are ever returned
Never raises.
"""
from __future__ import annotations

import re
from pathlib import Path

from common import Result

DEMANDS_FILE = "DEMANDS.md"
HEADER = ("# Demands (one line per user requirement; every line needs a check)\n"
          "# formats: ui: \"text\" | out: \"regex\" | run: \"cmd\" => \"regex\" | file: \"path\"\n"
          "#          flow: tap \"X\"; type \"Y\"; expect \"Z\" | manual proof: <what proves it>\n")
MANUAL = "manual proof: <where implemented>"


def _rx(p: str) -> re.Pattern:
    return re.compile(p, re.I)


# ---------------------------------------------------------------- keyword families (EN + HE)
ANDROID_RX = _rx(r"\b(?:android|phone|apk|mobile|smartphone|tablet)\b|אנדרואיד|טלפון|נייד")
DESKTOP_RX = _rx(r"\b(?:windows|desktop|gui|window|pc|laptop)\b|מחשב|חלונות|שולחן")
WEB_RX = _rx(r"\b(?:web|website|site|browser|pwa|webapp|html)\b|אתר|דפדפן")
GAME_RX = _rx(r"\b(?:game|games|arcade|puzzle|platformer|shooter)\b|משחק")
API_RX = _rx(r"\b(?:api|server|backend|rest|endpoint|microservice)\b|שרת")
CLI_RX = _rx(r"\b(?:cli|command[- ]line|terminal|console|command|tool|script)\b|שורת פקודה|טרמינל")
NATIVE_RX = _rx(r"\b(?:native|material|compose|kotlin|jetpack|complex|professional|production|database|login)\b")
SIMPLE_RX = _rx(r"\b(?:simple|small|quick|tiny|basic|calculat\w*|counter|timer|tip)\b")
INSTALL_RX = _rx(r"\binstall(?:ed|s|ing)?\b|\bsideload\b|התקן")
LANG_RX = {
    "python": _rx(r"\bpython\b|\bpygame\b|\btkinter\b"),
    "qt": _rx(r"\bqt\b|\bpyqt\b|\bpyside\b"),
    "node": _rx(r"\bnode(?:\.js|js)?\b|\bjavascript\b|\btypescript\b"),
    "rust": _rx(r"\brust\b|\bcargo\b"),
    "go": _rx(r"\bgolang\b|\bgo(?= (?:command|cli|program|app|tool))|\bin go\b"),
    "cpp": _rx(r"c\+\+|\bcpp\b|\bcmake\b|\bmingw\b"),
    "java": _rx(r"\bjava\b"),
    "dotnet": _rx(r"c#|\bcsharp\b|\.net\b|\bdotnet\b|\bwinforms\b|\bwpf\b"),
    "powershell": _rx(r"\bpowershell\b|\bps1\b"),
    "flutter": _rx(r"\bflutter\b"),
    "react": _rx(r"\breact\b"),
    "electron": _rx(r"\belectron\b"),
}
CLI_BY_LANG = [("python", "python-cli"), ("node", "node-cli"), ("rust", "rust-cli"), ("go", "go-cli"),
               ("cpp", "cpp-cmake"), ("java", "java-cli"), ("dotnet", "dotnet-console"),
               ("powershell", "ps-module")]

# ---------------------------------------------------------------- demand parsing
CLI_KINDS = {"python-cli", "node-cli", "rust-cli", "go-cli", "cpp-cmake", "java-cli", "dotnet-console",
             "ps-module", "node-server", "python-web"}
BEHAVIOUR_RX = _rx(r"\b(?:calculat\w*|comput\w*|split\w*|sum\w*|total\w*|convert\w*|count\w*|sort\w*|"
                   r"filter\w*|search\w*|validat\w*|sav\w*|load\w*|add\w*|remov\w*|delet\w*|send\w*|"
                   r"pars\w*|compar\w*|generat\w*|return\w*|produc\w*|round\w*|store\w*|updat\w*|"
                   r"tip|percent\w*|divid\w*|multipl\w*|subtract\w*)\b")
VAGUE_RX = _rx(r"\b(?:nice|fast|quick(?:ly)?|modern|dark|beautiful|pretty|clean|intuitive|smooth|"
               r"responsive|professional|user[- ]friendly|elegant|colorful|good[- ]looking|simple)\b")
FLOW_RX = _rx(r"\b(?:tap|click|press|select)\b.*?\b(?:shows?|displays?|appears?|expect|results? in)\b")
TAP_RX = _rx(r"\b(?:tap|click|press|select)\s+(?:on\s+|the\s+)?[\"“]?([^\"”,]+?)[\"”]?"
             r"(?=\s+(?:and|then|it|the|shows?|displays?)\b|\s*,|\s*$)")
EXP_RX = _rx(r"\b(?:shows?|displays?|appears?|expect|results? in)\s+(?:the\s+|a\s+|an\s+)?[\"“]?"
             r"([^\"”.\n]+?)[\"”]?(?:\s+in\b[^.\n]*)?\s*$")
FILE_RX = _rx(r"[\w\-/\\]+\.(?:txt|json|csv|md|html|png|jpe?g|xlsx|pdf|db|sqlite|log|xml|ya?ml)\b")
FORMAT_RX = _rx(r"\b(?:decimals?|format|formatted|currency|percent|rounded?|digits?)\b")
DEC_RX = _rx(r"(\d+)\s*(?:decimals?|digits?)")
UI_RX = _rx(r"\b(?:button|label|labeled|labelled|screen|title|titled|shows?|displays?|page|text|"
            r"heading|header|tab|menu|field|caption|message)\b|כפתור|תווית|כותרת|מסך")
QUOTE_RX = re.compile(r"[\"“]([^\"”\n]{1,60})[\"”]")

# example lines: `calc 2 3 -> 5` / "Example: calc 2 3 -> 5" / a bare line "x 10 -> 6.21"
EX_TICK_RX = _rx(r"(?:(?:example|examples|e\.g\.)\s*:?\s*)?`([^`\n]+?)\s*(?:->|=>|→)\s*([^`\n]+?)`")
EX_LINE_RX = re.compile(r"^[ \t]*(?:(?i:example|examples)\s*:\s*)?([A-Za-z][\w.\- ]*?\s[\w.\- ]*?)\s*"
                        r"(?:->|=>|→)\s*([^\n]+?)[ \t]*$", re.M)

BULLET_RX = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+")
SENT_SPLIT_RX = re.compile(r"(?<=[.!?;])\s+")
COMMA_AND_RX = re.compile(r",\s*|\s+and\s+")
NAME_CALL_SUB_RX = _rx(r"\s*(?:called|named)\s+[\"“]?[^\"”\n,.;!?]{2,40}?[\"”]?"
                       r"(?=\s+(?:that|which|with|to|for|and|where|in|on)\b|\s*[,.;!?\n]|\s*$)")
NAME_CALL_RX = _rx(r"(?:called|named)\s+[\"“]?([^\"”\n,.;!?]{2,40}?)[\"”]?"
                   r"(?=\s+(?:that|which|with|to|for|and|where|in|on)\b|\s*[,.;!?\n]|\s*$)")
NAME_QUOTE_RX = _rx(r"(?:called|named|app|name|titled)\s+[\"“]([^\"”\n]{2,40})[\"”]")
NAME_APP_RX = re.compile(r"\bapp\s+([A-Z][\w-]*(?:\s+[A-Z][\w-]*){0,3})")
HE_NAME_RX = re.compile(r"בשם\s+([^\s,.;!?]+(?:\s+[^\s,.;!?]+)?)")
HE_NAME_SUB_RX = re.compile(r"\s*בשם\s+[^\s,.;!?]+(?:\s+[^\s,.;!?]+)?")
VERB_RX = _rx(r"^(?:please\s+)?(?:i\s+(?:want|need)\s+(?:you\s+)?(?:to\s+)?)?"
              r"(?:create|build|make|develop|write|generate|install|design|give)\b\s*")
HE_VERB_RX = re.compile(r"^(?:צור|בנה|הכן|התקן|כתוב|עשה)\s+")
LEAD_STOP = {"a", "an", "the", "my", "on", "in", "for", "of", "to", "it", "me", "that", "which",
             "app", "application", "program", "tool", "game", "cli", "script", "website", "site",
             "project", "android", "phone", "desktop", "windows", "pc", "computer", "device",
             "python", "java", "kotlin", "node", "rust", "go", "c", "please", "new",
             "אפליקציה", "לאנדרואיד", "לשולחן", "העבודה", "למחשב"}
TITLE_STOP = LEAD_STOP | {"create", "build", "make", "install", "with", "simple", "fast", "and",
                          "want", "need", "called", "named", "is", "this", "some", "use"}


# ---------------------------------------------------------------- kind scoring
def _score(t: str, L: set) -> dict:
    """kind -> [score, [reasons]] (insertion order = tie-break order)."""
    S: dict = {}

    def add(kind, pts, why):
        e = S.setdefault(kind, [0, []])
        e[0] += pts
        if why not in e[1]:
            e[1].append(why)

    android = bool(ANDROID_RX.search(t))
    desk = bool(DESKTOP_RX.search(t))
    web = bool(WEB_RX.search(t))
    game = bool(GAME_RX.search(t))
    api = bool(API_RX.search(t))
    cli = bool(CLI_RX.search(t))
    if android:
        add("android-webview", 3, "Android app")
        add("android-compose", 3, "Android app")
        if NATIVE_RX.search(t):
            add("android-compose", 4, "native/material/complex UI asked")
        elif SIMPLE_RX.search(t):
            add("android-webview", 3, "simple UI")
        if "java" in L:
            add("android-java", 8, "Java requested")
    if game:
        if android:
            add("android-webview", 4, "game on Android (HTML5 in WebView)")
        elif desk:
            add("python-game", 8, "desktop game (pygame)")
        else:
            add("web-app", 3, "browser game")
            add("web-game", 4, "browser game (web-game kind)")
    if desk and not android:
        add("python-gui", 4, "Windows/desktop GUI")
        if "dotnet" in L:
            add("dotnet-winforms", 6, "C#/.NET desktop")
        if "qt" in L or re.search(r"professional", t, re.I):
            add("python-qt", 8, "Qt/professional GUI")
        if "electron" in L:
            add("electron-app", 6, "Electron requested")
        if "java" in L:
            add("java-gui", 6, "Java GUI")
        if re.search(r"\bwpf\b", t, re.I):
            add("dotnet-wpf", 6, "WPF requested")
        if "flutter" in L:
            add("flutter-app", 6, "Flutter requested")
        if "python" in L:
            add("python-gui", 2, "Python")
    if web and not android:
        add("web-app", 5, "web/browser app")
        if "react" in L:
            add("web-react", 6, "React requested")
    if api:
        add("node-server", 5, "API/server")
        add("python-web", 5, "API/server")
    if cli and not (android or desk or web):
        hit = False
        for lang, kind in CLI_BY_LANG:
            if lang in L:
                add(kind, 6, f"{lang} command-line app")
                hit = True
        if not hit:
            add("python-cli", 4, "command-line app (default Python)")
    if "electron" in L and not desk:
        add("electron-app", 6, "Electron requested")
    if "flutter" in L and android:
        add("flutter-app", 6, "Flutter requested")
    if "powershell" in L:
        add("ps-module", 6, "PowerShell requested")
    if not S:
        add("web-app", 2, "no platform keyword: default web app")
    return S


# ---------------------------------------------------------------- name
def _name(t: str) -> str:
    m = NAME_CALL_RX.search(t) or NAME_QUOTE_RX.search(t) or NAME_APP_RX.search(t) or HE_NAME_RX.search(t)
    if m:
        name = m.group(1)
    else:
        words = [w for w in re.findall(r"[A-Za-z][A-Za-z]+", t) if w.lower() not in TITLE_STOP]
        name = " ".join(w.capitalize() for w in words[:2]) or "My App"
    name = re.sub(r"[\"“”|]", "", name).strip()[:40]
    return name or "My App"


# ---------------------------------------------------------------- demands
def _strip_lead(c: str) -> str:
    toks = c.split()
    while toks and toks[0].lower().strip(",.;:!?\"'") in LEAD_STOP:
        toks.pop(0)
    return " ".join(toks)


def _clean(piece: str) -> str:
    c = NAME_CALL_SUB_RX.sub(" ", piece)
    c = HE_NAME_SUB_RX.sub(" ", c)
    c = VERB_RX.sub("", c.strip(), count=1)
    c = HE_VERB_RX.sub("", c.strip(), count=1)
    c = _strip_lead(c)
    return re.sub(r"\s+", " ", c).strip(" ,-:")


def _flow(c: str) -> str:
    tap = TAP_RX.search(c)
    exp = EXP_RX.search(c)
    if not (tap and exp):
        return ""
    a, b = tap.group(1).strip(), exp.group(1).strip()
    if not a or not b or '"' in a or '"' in b:
        return ""
    return f'flow: tap "{a}"; expect "{b}"'


PCT_RX = re.compile(r"((?:\d+(?:\.\d+)?/)*\d+(?:\.\d+)?)\s*%")


def _template(kind: str, c: str) -> str:
    """Behaviour/computation clause -> a real check with placeholders the model must fill."""
    pm = PCT_RX.search(c)
    pcts = pm.group(1).split("/") if pm else []
    ex_out = f"{100 * float(pcts[len(pcts) // 2]) / 100:.2f}" if pcts else ""
    if kind in CLI_KINDS:
        if pcts:
            return (f'run: "<command with example args, e.g. 100 {pcts[len(pcts) // 2]}>" => '
                    f'"{re.escape(ex_out)}"')
        return 'run: "<command with example args>" => "<expected output regex>"'
    ex_in = "100" if pcts else "<example input>"
    exp = ex_out or "<expected result text>"
    return f'flow: tap "<input field>"; type "{ex_in}"; tap "<button>"; expect "{exp}"'


def _check(c: str, kind: str = "") -> str:
    if VAGUE_RX.search(c) and not BEHAVIOUR_RX.search(c):
        return MANUAL
    if FLOW_RX.search(c):
        f = _flow(c)
        if f:
            return f
    m = FILE_RX.search(c)
    if m:
        return f'file: "{m.group(0)}"'
    if FORMAT_RX.search(c):
        dec = DEC_RX.search(c)
        return f'out: "\\d+\\.\\d{{{dec.group(1)}}}"' if dec else 'out: "\\d"'
    if UI_RX.search(c):
        q = QUOTE_RX.search(c)
        if q:
            return f'ui: "{q.group(1)}"'
        caps = [re.sub(r"[^\w-]", "", w) for w in c.split()[1:] if w[:1].isupper()]
        if caps:
            return f'ui: "{caps[0]}"'
    return _template(kind, c)


def _sentences(text: str) -> list:
    out = []
    for line in text.splitlines():
        line = BULLET_RX.sub("", line).strip()
        if not line:
            continue
        for s in SENT_SPLIT_RX.split(line):
            s = s.strip().rstrip(".!?;").strip()
            if s:
                out.append(s)
    return out


def _demands(t: str, name: str, install: bool, kind: str) -> list:
    """Return ready-to-write '- [ ] text | check' lines."""
    examples = []

    def take(m):
        examples.append((m.group(1).strip(), m.group(2).strip()))
        return "\n"

    body = EX_TICK_RX.sub(take, t)
    body = EX_LINE_RX.sub(take, body)
    items = []  # (text, check)
    for cmd, exp in examples:
        cmd, exp = cmd.replace('"', ""), exp.replace('"', "")
        items.append((f"Command {cmd} prints {exp}", f'run: "{cmd}" => "{re.escape(exp)}"'))
    for s in _sentences(body):
        pieces = [s] if FLOW_RX.search(s) else [p for p in COMMA_AND_RX.split(s) if p and p.strip()]
        for piece in pieces:
            c = _clean(piece)
            if not re.search(r"[A-Za-z֐-׿]{3,}", c):
                continue
            text = c.replace("|", "/")
            text = text[0].upper() + text[1:]
            items.append((text[:160], _check(c, kind)))
    lines = [f'App launches and shows real content | ui: "{name}"']
    if install:
        lines.append(f'Installed on the device and launches | ui: "{name}"')
    seen = {ln.lower() for ln in lines}
    for text, check in items:
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        lines.append(f"{text} | {check}")
    return [f"- [ ] {ln}" for ln in lines]


def _key(line: str):
    m = re.match(r"^\s*[-*+]\s*\[[ xX]\]\s*(.+)$", line)
    return m.group(1).split(" | ")[0].strip().lower() if m else None


def _write_demands(d, lines: list) -> str:
    p = Path(d)
    p.mkdir(parents=True, exist_ok=True)
    f = p / DEMANDS_FILE
    old = f.read_text(encoding="utf-8", errors="replace") if f.is_file() else None
    have = {_key(x) for x in (old or "").splitlines()}
    fresh = []
    for ln in lines:
        k = _key(ln)
        if k in have:
            continue
        have.add(k)
        fresh.append(ln)
    if old is None:
        f.write_text(HEADER + "\n".join(fresh) + ("\n" if fresh else ""), encoding="utf-8")
        return f"DEMANDS.md created: {len(fresh)} line(s) at {f}"
    if fresh:
        sep = "" if (not old or old.endswith("\n")) else "\n"
        f.write_text(old + sep + "\n".join(fresh) + "\n", encoding="utf-8")
    return f"DEMANDS.md appended: {len(fresh)} new line(s) at {f} (existing lines kept)"


# ---------------------------------------------------------------- entry point
def _plan(text: str, d, kinds: set) -> Result:
    t = text.strip()
    if not t:
        return Result(False, "empty request", log="plan: give the user's request as text")
    L = {k for k, rx in LANG_RX.items() if rx.search(t)}
    S = _score(t, L)
    ranked = sorted(((sc, k, why) for k, (sc, why) in S.items() if sc > 0), key=lambda x: -x[0])
    avail = [r for r in ranked if r[1] in kinds]
    missing = [r for r in ranked if r[1] not in kinds]
    if not avail:
        return Result(False, "no installed kind fits this request",
                      log="NOT INSTALLED (would fit): " + "; ".join(
                          f"{k} ({'; '.join(w)})" for _, k, w in missing) + "\n"
                          + "installed kinds: " + ", ".join(sorted(kinds)))
    _, kind, _ = avail[0]
    name = _name(t)
    install = bool(INSTALL_RX.search(t))
    demands = _demands(t, name, install, kind)

    log = ["KIND RANKING (installed kinds, top 3):"]
    for i, (sc, k, why) in enumerate(avail[:3], 1):
        log.append(f"  {i}. {k}  score {sc}  - {'; '.join(why)}")
    if missing:
        log.append("NOT INSTALLED (fits, unavailable here): " + "; ".join(
            f"{k} ({sc}: {'; '.join(w)})" for sc, k, w in missing[:4]))
    log.append(f'NAME: "{name}"' + ("   INSTALL requested" if install else ""))
    log.append(f"DEMANDS ({len(demands)}):")
    log += ["  " + x for x in demands]
    if d is not None:
        log.append(_write_demands(d, demands))
    else:
        log.append("DEMANDS draft only (no project dir given, nothing written)")
    log.append(f'NEXT: appforge new {kind} "{name}" ; then fill DEMANDS.md, implement every line, '
               f'appforge verify')
    summary = f'{kind} "{name}", {len(demands)} demand line(s)'
    return Result(True, summary, log="\n".join(log),
                  details={"kind": kind, "demands": demands, "name": name})


def plan(text, d=None, kinds=()) -> Result:
    try:
        return _plan(text or "", d, set(kinds or ()))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"plan error: {e!r}", log=repr(e))
