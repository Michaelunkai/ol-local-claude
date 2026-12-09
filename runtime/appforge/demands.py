"""appforge demands: parse DEMANDS.md, check every demand against evidence, tick the passes.

Line format:  - [ ] <text> | <check> | <check> ...
Checks:       ui: "X"   out: "regex"   run: "cmd" => "regex"   file: "path"
              flow: tap "A"; type "B"; expect "C"   manual proof: <file or "quoted string">
Never raises: check() always returns a Result.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from common import Result, run, tail, tool_env, SKIP_DIRS, evidence_dir  # noqa: E402

DEMANDS_FILE = "DEMANDS.md"
REPORT_REL = Path(".appforge") / "demands-report.md"
MISSING_MSG = "Write DEMANDS.md: one line per user requirement with a check (see appforge guide)"
NO_CHECK_MSG = "add a check to this demand"
MANUAL_MSG = "manual demand needs proof: name the file/line that implements it"

PASS, FAIL, PENDING = "PASS", "FAIL", "PENDING"

LINE_RE = re.compile(r"^\s*[-*+]\s*\[([ xX])\]\s*(.*?)\s*$")
KEYS = r"(?:ui|out|run|file|flow|manual\s+proof|manual)"
# split on " | " (or "|" directly before a known check keyword); a regex like "a|b" is kept whole
SPLIT_RE = re.compile(r"\s*\|\s*(?=" + KEYS + r"\s*:)|\s+\|\s+")
CHECK_RE = re.compile(r"^(" + KEYS + r")\s*:\s*(.*)$", re.I | re.S)
_QUOTES = "\"'`"


def _unquote(s: str) -> str:
    s = (s or "").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in _QUOTES:
        return s[1:-1]
    if s[:1] in _QUOTES and len(s) > 1:
        return s[1:]
    if s[-1:] in _QUOTES and len(s) > 1:
        return s[:-1]
    return s


def _lines(text: str) -> list[str]:
    return re.findall(r"[^\n]*\n|[^\n]+$", text)


def _parse_check(seg: str):
    m = CHECK_RE.match(seg.strip())
    if not m:
        return ("unknown", seg.strip())
    kind = re.sub(r"\s+", " ", m.group(1).lower())
    arg = m.group(2).strip()
    if kind == "manual proof":
        kind = "manual"
    if kind == "run":
        cmd, _, rx = arg.partition("=>")
        return ("run", (_unquote(cmd), _unquote(rx) if rx.strip() else None))
    if kind == "flow":
        return ("flow", arg)
    if kind == "manual":
        return ("manual", arg)
    return (kind, _unquote(arg))


def parse_text(text: str) -> list[dict]:
    out = []
    for n, raw in enumerate(_lines(text or ""), 1):
        line = raw.rstrip("\r\n")
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = LINE_RE.match(line)
        if not m:
            continue
        body = m.group(2)
        parts = [p.strip() for p in SPLIT_RE.split(body)]
        text_part = parts[0] if parts else ""
        checks = [_parse_check(p) for p in parts[1:] if p]
        proof = next((a for k, a in checks if k == "manual"), None)
        out.append({"line_no": n, "text": text_part, "checks": checks,
                    "done": m.group(1) in "xX", "proof": proof})
    return out


def _read_demands_text(d) -> str | None:
    p = Path(d)
    if p.is_dir():
        p = p / DEMANDS_FILE
    if p.is_file():
        return p.read_bytes().decode("utf-8", errors="replace")
    return None


def parse(d) -> list[dict]:
    """d = project dir (reads DEMANDS.md), a path to a DEMANDS.md file, or raw text."""
    text = _read_demands_text(d)
    if text is None:
        text = d if isinstance(d, str) and "- [" in d else ""
    return parse_text(text)


def _tail_lines(out: str, n: int = 5) -> str:
    lines = [l.strip() for l in (out or "").splitlines() if l.strip()]
    return " / ".join(lines[-n:]) if lines else "(no output)"


def _iter_files(root: Path):
    for dp, dns, fns in os.walk(root):
        dns[:] = [x for x in dns if x not in SKIP_DIRS and x != ".appforge"]
        for fn in fns:
            p = Path(dp) / fn
            if p.resolve() == (root / DEMANDS_FILE).resolve():
                continue
            yield p


def _ev_ui(arg, ctx):
    needle = arg.strip()
    if not needle:
        return FAIL, "empty ui check"
    if not ctx["texts"] and not ctx["stdout"]:
        if ctx["installed"]:
            return FAIL, "no UI text captured from installed app"
        return PENDING, "no UI evidence yet"
    hay = list(ctx["texts"]) + [ctx["stdout"]]
    if any(needle.lower() in h.lower() for h in hay):
        return PASS, f'found "{needle}"'
    return FAIL, f'"{needle}" not in visible texts/stdout'


def _ev_out(arg, ctx):
    try:
        found = re.search(arg, ctx["stdout"], re.M | re.I)
    except re.error as e:
        return FAIL, f"bad regex {arg!r}: {e}"
    return (PASS, f"stdout matches /{arg}/") if found else (FAIL, f"/{arg}/ not in stdout")


def _ev_run(arg, ctx):
    cmd, rx = arg
    if not cmd:
        return FAIL, "empty run command"
    rc, out = run(cmd, cwd=ctx["d"], shell=True, timeout=120, env=ctx["env"])
    tl = _tail_lines(out)
    if rc != 0:
        return FAIL, f"rc={rc}; last output: {tl}"
    if rx:
        try:
            ok = re.search(rx, out, re.M | re.I)
        except re.error as e:
            return FAIL, f"bad regex {rx!r}: {e}"
        if not ok:
            return FAIL, f"rc=0 but output did not match /{rx}/; last output: {tl}"
        return PASS, f"rc=0, output matches /{rx}/"
    return PASS, "rc=0"


def _ev_file(arg, ctx):
    root = ctx["d"].resolve()
    p = (root / arg).resolve()
    try:
        p.relative_to(root)
    except ValueError:
        return FAIL, f"{arg} is outside the project"
    if not p.exists():
        return FAIL, f"{arg} missing"
    if p.is_dir():
        return (PASS, f"{arg}/ has content") if any(p.iterdir()) else (FAIL, f"{arg}/ is empty")
    size = p.stat().st_size
    return (PASS, f"{arg} ({size} bytes)") if size > 0 else (FAIL, f"{arg} is empty")


def _ev_flow(arg, ctx):
    fr = ctx["flow_runner"]
    if callable(fr):
        try:
            r = fr(arg)
        except Exception as e:  # noqa: BLE001
            return FAIL, f"flow runner error: {e!r}"
        ok = bool(getattr(r, "ok", False))
        summ = str(getattr(r, "summary", "") or "")
        return (PASS if ok else FAIL), (summ or ("flow ok" if ok else "flow failed"))
    if ctx["installed"]:
        return FAIL, "no flow runner for installed app"
    return PENDING, "no flow runner yet"


def _ev_manual(arg, ctx):
    proof = (arg or "").strip()
    if not proof:
        return FAIL, MANUAL_MSG
    root = ctx["d"].resolve()
    for tok in re.split(r"[\s,;()\[\]<>\"'`]+", proof):
        t = re.sub(r":\d+(?:-\d+)?$", "", tok.strip().rstrip(".:"))
        if not t or t.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", t):
            continue
        if "/" not in t and "\\" not in t and "." not in t:
            continue
        p = (root / t).resolve()
        try:
            p.relative_to(root)
        except ValueError:
            continue
        if p.is_file() and p != (root / DEMANDS_FILE).resolve():
            return PASS, f"proof file {t} exists"
    quoted = [a or b or c for a, b, c in re.findall(r"\"([^\"]+)\"|'([^']+)'|`([^`]+)`", proof)]
    quoted = [q for q in quoted if len(q.strip()) >= 2]
    for q in quoted:
        for f in _iter_files(root):
            try:
                if f.stat().st_size > 2_000_000:
                    continue
                if q in f.read_text(encoding="utf-8", errors="ignore"):
                    return PASS, f'quoted "{q}" found in {f.relative_to(root).as_posix()}'
            except OSError:
                continue
    return FAIL, MANUAL_MSG


_HANDLERS = {"ui": _ev_ui, "out": _ev_out, "file": _ev_file, "flow": _ev_flow, "manual": _ev_manual}


PLACEHOLDER_RE = re.compile(r"<([A-Za-z][^<>]{0,60})>")
PLACEHOLDER_WORDS = {"input", "field", "button", "command", "expected", "where", "example",
                     "result", "regex", "text", "name"}


def _find_placeholder(arg):
    """Template leftovers like <input field> or <expected result text>. Plain tags (<h1>) pass."""
    flat = arg if isinstance(arg, str) else " ".join(str(x or "") for x in arg)
    for m in PLACEHOLDER_RE.finditer(flat):
        inner = m.group(1)
        words = set(re.findall(r"[a-z]+", inner.lower()))
        if " " in inner.strip() or words & PLACEHOLDER_WORDS:
            return m.group(0)
    return None


def _eval_check(kind, arg, ctx):
    ph = _find_placeholder(arg)
    if ph:
        return FAIL, f"fill in the placeholder {ph} with the real value from your app"
    if kind == "run":
        return _ev_run(arg, ctx)
    fn = _HANDLERS.get(kind)
    if fn is None:
        return FAIL, f"unknown check: {arg}"
    return fn(arg, ctx)


def _eval_demand(dm, ctx):
    if not dm["checks"]:
        return FAIL, NO_CHECK_MSG
    statuses, reasons = [], []
    for kind, arg in dm["checks"]:
        st, why = _eval_check(kind, arg, ctx)
        statuses.append(st)
        reasons.append(why)
    if FAIL in statuses:
        status = FAIL
    elif PENDING in statuses:
        status = PENDING
    else:
        status = PASS
    return status, "; ".join(reasons)


def _tick(path: Path, line_nos: list[int]) -> None:
    lines = _lines(path.read_bytes().decode("utf-8", errors="replace"))
    changed = False
    for n in line_nos:
        i = n - 1
        if 0 <= i < len(lines):
            new = re.sub(r"^(\s*[-*+]\s*\[) \]", r"\1x]", lines[i], count=1)
            if new != lines[i]:
                lines[i] = new
                changed = True
    if changed:
        path.write_bytes("".join(lines).encode("utf-8"))


def _fail(msg: str) -> Result:
    return Result(False, msg, log=msg, details={"demands": []})


def check(d, evidence=None) -> Result:
    try:
        return _check(Path(d), evidence if isinstance(evidence, dict) else {})
    except Exception as e:  # noqa: BLE001
        return _fail(f"demands check error: {e!r}")


def _sandbox_env(sb: Path) -> dict:
    """Env for run: checks: user-data dirs point into a throwaway sandbox."""
    keys = {k: str(sb / k) for k in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                                     "XDG_DATA_HOME", "XDG_CONFIG_HOME", "TEMP", "TMP")}
    for v in keys.values():
        Path(v).mkdir(parents=True, exist_ok=True)
    keys["APPFORGE_SANDBOX"] = str(sb)
    return tool_env(keys)


def _check(d: Path, ev: dict) -> Result:
    sb = Path(tempfile.mkdtemp(prefix="appforge-sandbox-"))
    try:
        return _check_in(d, ev, sb)
    finally:
        shutil.rmtree(sb, ignore_errors=True)


def _check_in(d: Path, ev: dict, sb: Path) -> Result:
    path = d / DEMANDS_FILE
    if not path.is_file():
        return _fail(MISSING_MSG)
    demands = parse_text(path.read_bytes().decode("utf-8", errors="replace"))
    if not demands:
        return _fail(MISSING_MSG)
    ctx = {
        "d": d,
        "installed": bool(ev.get("installed")),
        "stdout": str(ev.get("stdout") or ""),
        "texts": [str(t) for t in (ev.get("texts") or [])],
        "flow_runner": ev.get("flow_runner"),
        "env": _sandbox_env(sb),
    }
    rows = []
    for n, dm in enumerate(demands, 1):
        status, reason = _eval_demand(dm, ctx)
        if status == PENDING and ctx["installed"]:
            status, reason = FAIL, "pending on installed app: " + reason
        rows.append({"n": n, "line_no": dm["line_no"], "text": dm["text"],
                     "status": status, "reason": reason})

    npass = sum(r["status"] == PASS for r in rows)
    npend = sum(r["status"] == PENDING for r in rows)
    nfail = sum(r["status"] == FAIL for r in rows)
    summary = f"{npass}/{len(rows)} PASS, {npend} pending, {nfail} fail"
    body = [f"{r['status']}  D{r['n']} {r['text']} — {r['reason']}" for r in rows]
    report = "\n".join(body + ["", summary]) + "\n"

    rp = d / REPORT_REL
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(report, encoding="utf-8")
    _tick(path, [r["line_no"] for r in rows if r["status"] == PASS])

    return Result(nfail == 0, summary, log=tail(report), artifacts=[str(rp)],
                  details={"demands": rows, "counts": {"pass": npass, "pending": npend,
                                                        "fail": nfail}})


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    if not argv:
        print("usage: python demands.py <project-dir>")
        return 2
    d = Path(argv[0]).resolve()
    ev: dict = {}
    for name in ("install-evidence.json", "verify-evidence.json"):
        p = evidence_dir(d) / name
        if p.is_file():
            ev = json.loads(p.read_text(encoding="utf-8"))
            ev.setdefault("installed", name.startswith("install"))
            break
    res = check(d, ev)
    print(res.log)
    print(res.summary)
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
