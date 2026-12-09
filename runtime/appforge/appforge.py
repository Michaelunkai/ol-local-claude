#!/usr/bin/env python
"""appforge - build, verify and install REAL apps (any language). Gate: no install before verify PASS.

Usage:
  appforge kinds                         list app kinds (templates + build/test/smoke/install)
  appforge guide [kind]                  the build playbook (read it before you start)
  appforge new <kind> "<App Name>" [--dir D]   scaffold a known-good project (builds out of the box)
  appforge detect [dir]                  which kind a folder is
  appforge verify [dir] [--kind K]       smells + build + tests + run/smoke + DEMANDS.md checks -> stamp
  appforge install [dir] [--serial S]    install ONLY if verify passed for the current sources,
                                         then launch + check the INSTALLED app; rollback on failure
  appforge install-apk <apk> [--serial S]  gated raw APK install (inspect, install, launch, UI check)
  appforge demands [dir]                 re-check DEMANDS.md against the last evidence
  appforge doctor                        toolchains present / missing (auto-installs with --fix)
  appforge plan "<the user request>"     DEMANDS.md draft + best kind for the request (do this FIRST)
  appforge snippets [topic]              copy-ready code recipes (navigation, storage, timers, charts ...)
  appforge explain <logfile>             fix hints for a compiler/build error log
  appforge polish [dir]                  professional-quality advice (icons, a11y, layout) - never blocks
  appforge release [dir]                 signed release APK / Windows installer after verify PASS
Exit code 0 = PASS, 1 = FAIL (read the report, fix the code, run again), 2 = usage error.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "kinds"))

from common import Result, log, read_stamp, source_hash, write_stamp, evidence_dir, tail  # noqa: E402

LAW = """APP LAW (appforge) - an app is DONE only when it is REAL, VERIFIED and (if asked) INSTALLED.
1. appforge plan "<the user request, word for word>"  -> best kind + DEMANDS.md draft. Then appforge guide <kind>.
2. appforge new <kind> "<Name>"  (known-good project that builds, with an app icon) unless a project exists.
3. DEMANDS.md: one line per user requirement, each with a machine check
   (ui: "text on screen" | out: "regex in output" | run: "cmd" => "regex" | file: "path" |
    flow: tap "X"; type "Y"; expect "Z" | manual proof: <file that implements it>). Replace every <placeholder>.
4. Implement EVERY demand with real code: real screens, real data, real logic (appforge snippets <topic> = recipes).
   No placeholder text, no 'Hello World', no TODO stubs, no empty screens, no fake output.
5. appforge verify  (build + tests + run the app + check every demand). FAIL -> read the report and HINT lines
   (appforge explain <log>), fix, verify again until PASS. Apply appforge polish advice. Never skip, never fake.
6. Only then appforge install (Android: installs on the phone, launches it, reads the real screen, checks the
   demands there, rolls back if broken). Never run raw adb install. appforge release = signed APK / setup.exe.
7. Report DONE only with the PASS report lines (and the installed path / package name)."""


# ---------------------------------------------------------------- module loading
def opt_mod(name):
    try:
        return importlib.import_module(name)
    except Exception as e:  # noqa: BLE001
        log(f"module {name} unavailable: {e!r}")
        return None


def load_kinds() -> dict:
    kinds = {}
    for f in sorted((HERE / "kinds").glob("*.py")):
        if f.name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"afkind_{f.stem}", f)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            if getattr(m, "KIND", None):
                kinds[m.KIND] = m
        except Exception as e:  # noqa: BLE001
            log(f"kind file {f.name} failed to load: {e!r}")
    return kinds


def project_meta(d: Path) -> dict:
    p = d / ".appforge.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def detect_kind(d: Path, kinds: dict, forced: str | None = None):
    if forced:
        return kinds.get(forced)
    meta = project_meta(d)
    if meta.get("kind") in kinds:
        return kinds[meta["kind"]]
    best, score = None, 0
    for m in kinds.values():
        try:
            s = int(m.detect(d) or 0)
        except Exception:  # noqa: BLE001
            s = 0
        if s > score:
            best, score = m, s
    return best


def call(mod, fn, *a, default_ok=True, **kw) -> Result:
    f = getattr(mod, fn, None)
    if f is None:
        return Result(default_ok, f"{fn}: not provided by {getattr(mod, 'KIND', mod)} (skipped)")
    try:
        r = f(*a, **kw)
        return r if isinstance(r, Result) else Result(bool(r), f"{fn} returned {r!r}")
    except Exception as e:  # noqa: BLE001
        return Result(False, f"{fn} crashed: {e!r}", tail(traceback.format_exc(), 3000))


def show(stage: str, r: Result):
    mark = "PASS" if r.ok else "FAIL"
    print(f"== {stage}: {mark} - {r.summary}")
    if not r.ok and r.log:
        print(tail(r.log, 2500))
    if not r.ok:
        er = opt_mod("errors")
        if er and hasattr(er, "hints"):
            try:
                for h in (er.hints((r.summary or "") + "\n" + (r.log or "")) or [])[:6]:
                    print("HINT: " + h)
            except Exception:  # noqa: BLE001
                pass


# ---------------------------------------------------------------- commands
def cmd_kinds(kinds, a):
    for k, m in sorted(kinds.items()):
        print(f"{k:22} {getattr(m, 'DESCRIPTION', '')}")
    return 0


def cmd_guide(kinds, a):
    print(LAW)
    if a.kind:
        m = kinds.get(a.kind)
        if not m:
            print(f"unknown kind {a.kind}; kinds: {', '.join(sorted(kinds))}")
            return 2
        print(f"\n--- {a.kind} ---\n{getattr(m, 'GUIDE', '')}")
    else:
        print("\nKinds: " + ", ".join(sorted(kinds)) + "\nRun: appforge guide <kind>")
    return 0


def cmd_new(kinds, a):
    m = kinds.get(a.kind)
    if not m:
        print(f"unknown kind {a.kind}; kinds: {', '.join(sorted(kinds))}")
        return 2
    d = Path(a.dir or ".").resolve()
    if a.dir is None:
        from common import names
        d = d / names(a.name)["__APP_SLUG__"]
    if d.exists() and any(d.iterdir()):
        print(f"[appforge] {d} is not empty - pick another --dir")
        return 2
    d.mkdir(parents=True, exist_ok=True)
    r = call(m, "scaffold", a.name, d, {}, default_ok=False)
    show("scaffold", r)
    if r.ok:
        (d / ".appforge.json").write_text(json.dumps({"kind": a.kind, "name": a.name}, indent=1), encoding="utf-8")
        am = opt_mod("assets")
        if am and hasattr(am, "apply"):
            show("icons", call(am, "apply", d, a.kind, a.name))
        dm = d / "DEMANDS.md"
        if not dm.exists():
            dm.write_text("# Demands (one line per user requirement; every line needs a check)\n"
                          "# formats: ui: \"text\" | out: \"regex\" | run: \"cmd\" => \"regex\" | file: \"path\"\n"
                          "#          flow: tap \"X\"; type \"Y\"; expect \"Z\" | manual  proof: <what proves it>\n",
                          encoding="utf-8")
        print(f"\nCreated {d}\nNEXT: fill DEMANDS.md, implement every demand, then: appforge verify \"{d}\"")
    return 0 if r.ok else 1


def run_demands(d: Path, evidence: dict) -> Result:
    dm = opt_mod("demands")
    if dm is None or not hasattr(dm, "check"):
        return Result(False, "demands module missing")
    return call(dm, "check", d, evidence, default_ok=False)


def cmd_verify(kinds, a, quiet_ok=False) -> int:
    d = Path(a.dir or ".").resolve()
    m = detect_kind(d, kinds, getattr(a, "kind", None))
    if not m:
        print(f"[appforge] cannot tell what kind of project {d} is. Use --kind (kinds: {', '.join(sorted(kinds))})"
              " or start with appforge new.")
        return 1
    print(f"[appforge] verify {d} as {m.KIND}")
    results, ok = {}, True
    tc = opt_mod("toolchains")
    if tc and hasattr(tc, "ensure"):
        r = call(tc, "ensure", m.KIND)
        show("toolchain", r)
        results["toolchain"] = r
        if not r.ok:
            return 1
    sm = opt_mod("smells")
    r = call(sm, "check", d, m.KIND) if sm else Result(True, "smells module missing (skipped)")
    if hasattr(m, "smells"):
        r2 = call(m, "smells", d)
        r = Result(r.ok and r2.ok, f"{r.summary}; {r2.summary}", r.log + "\n" + r2.log)
    show("smells", r)
    results["smells"] = r
    ok &= r.ok
    b = call(m, "build", d, {}, default_ok=False)
    show("build", b)
    results["build"] = b
    if not b.ok:
        write_stamp(d, m.KIND, {**results, "verdict": "FAIL"})
        print("VERDICT: FAIL (build) - fix the errors above and run appforge verify again")
        return 1
    t = call(m, "test", d, {}, default_ok=False)
    show("test", t)
    results["test"] = t
    ok &= t.ok
    s = call(m, "smoke", d, {}, b, default_ok=False)
    show("smoke", s)
    results["smoke"] = s
    ok &= s.ok
    po = opt_mod("polish")
    if po and hasattr(po, "check"):
        pr = call(po, "check", d, m.KIND)
        print(f"== polish (advice, never blocks): {pr.summary}")
        if pr.log:
            print(tail(pr.log, 1500))
    evidence = dict(s.details or {})
    evidence["artifacts"] = [str(x) for x in b.artifacts]
    dr = run_demands(d, evidence)
    show("demands", dr)
    results["demands"] = dr
    ok &= dr.ok
    (evidence_dir(d) / "verify-evidence.json").write_text(json.dumps(evidence, indent=1, default=str), encoding="utf-8")
    write_stamp(d, m.KIND, {**results, "verdict": "PASS" if ok else "FAIL"})
    print(f"VERDICT: {'PASS' if ok else 'FAIL'}  ({m.KIND}, sources {source_hash(d)})")
    if b.artifacts:
        print("ARTIFACTS: " + " | ".join(str(x) for x in b.artifacts))
    if not ok:
        print("Fix every FAIL above, then run appforge verify again. Do NOT install or report done.")
    return 0 if ok else 1


def cmd_install(kinds, a) -> int:
    d = Path(a.dir or ".").resolve()
    m = detect_kind(d, kinds, getattr(a, "kind", None))
    if not m:
        print("[appforge] unknown project kind - run appforge verify first")
        return 1
    st = read_stamp(d)
    fresh = st and st.get("hash") == source_hash(d) and st.get("results", {}).get("verdict") == "PASS"
    if not fresh:
        print("[appforge] sources changed or never verified -> running verify first")
        if cmd_verify(kinds, a) != 0:
            print("INSTALL REFUSED: verify did not pass. Fix the FAIL items, then run appforge install again.")
            return 1
        st = read_stamp(d)
    arts = st.get("results", {}).get("build", {}).get("artifacts", [])
    build_res = Result(True, "from stamp", artifacts=arts)
    opts = {"serial": a.serial}
    ins = call(m, "install", d, opts, build_res, default_ok=False)
    show("install", ins)
    if not ins.ok:
        call(m, "rollback", d, opts)
        print("VERDICT: INSTALL FAIL")
        return 1
    post = call(m, "post_install", d, opts, default_ok=False)
    show("post-install", post)
    evidence = dict(post.details or {})
    evidence["installed"] = True
    attach_flow_runner(evidence, a.serial)
    dr = run_demands(d, evidence)
    show("demands (installed app)", dr)
    ok = post.ok and dr.ok
    (evidence_dir(d) / "install-evidence.json").write_text(json.dumps(evidence, indent=1, default=str), encoding="utf-8")
    if not ok:
        rb = call(m, "rollback", d, opts)
        show("rollback", rb)
        print("VERDICT: INSTALL FAIL - the installed app does not meet the demands. It was rolled back. "
              "Fix the code, appforge verify, then appforge install again.")
        return 1
    write_stamp(d, m.KIND, {**st.get("results", {}), "install": ins, "post_install": post, "verdict": "PASS",
                            "installed": True})
    print(f"VERDICT: INSTALLED + VERIFIED ({m.KIND}) {ins.summary}")
    return 0


def attach_flow_runner(evidence: dict, serial=None):
    """Installed Android app: let `flow:` demands tap/type/expect on the real phone screen."""
    if evidence.get("flow_runner") or not evidence.get("package"):
        return
    dev = opt_mod("android_device")
    if not dev or not hasattr(dev, "ui_flow"):
        return
    ser = evidence.get("serial") or serial
    pkg = evidence["package"]

    def runner(steps_str, _s=ser, _p=pkg):
        try:
            return dev.ui_flow(_s, _p, steps_str)
        except Exception as e:  # noqa: BLE001
            return Result(False, f"flow error: {e!r}")
    evidence["flow_runner"] = runner


def find_project_for(path: Path) -> Path | None:
    for p in [path] + list(path.parents):
        if (p / ".appforge.json").exists() or (p / "DEMANDS.md").exists():
            return p
    return None


def cmd_install_apk(kinds, a) -> int:
    apk = Path(a.apk).resolve()
    if not apk.exists():
        print(f"[appforge] APK not found: {apk}")
        return 1
    ins = opt_mod("apk_inspect")
    dev = opt_mod("android_device")
    if ins:
        r = call(ins, "inspect", apk, default_ok=False)
        show("apk-inspect", r)
        if not r.ok:
            print("INSTALL REFUSED: the APK is empty/broken (see above). Fix the app, rebuild, then appforge install.")
            return 1
    if not dev:
        print("android_device module missing")
        return 1
    r = call(dev, "install_and_check", str(apk), a.serial, default_ok=False)
    show("install+launch+screen", r)
    proj = find_project_for(apk.parent)
    if r.ok and proj:
        dr = run_demands(proj, dict(r.details or {}, installed=True))
        show("demands (installed app)", dr)
        if not dr.ok:
            call(dev, "rollback", r.details or {}, a.serial)
            print("VERDICT: INSTALL FAIL - demands not met on the phone; rolled back.")
            return 1
    if not r.ok:
        print("VERDICT: INSTALL FAIL - the app crashed or shows an empty screen on the phone; rolled back.")
        return 1
    print("VERDICT: INSTALLED + VERIFIED " + r.summary)
    return 0


def cmd_demands(kinds, a) -> int:
    d = Path(a.dir or ".").resolve()
    ev = {}
    for name in ("install-evidence.json", "verify-evidence.json"):
        p = d / ".appforge" / "evidence" / name
        if p.exists():
            ev = json.loads(p.read_text(encoding="utf-8"))
            break
    r = run_demands(d, ev)
    show("demands", r)
    return 0 if r.ok else 1


def cmd_plan(kinds, a) -> int:
    pl = opt_mod("planner")
    if not pl:
        print("planner module missing")
        return 1
    text = " ".join(a.text) if a.text else sys.stdin.read()
    r = call(pl, "plan", text, Path(a.dir).resolve() if a.dir else None, sorted(kinds), default_ok=False)
    show("plan", r)
    print(r.log)
    return 0 if r.ok else 1


def cmd_explain(kinds, a) -> int:
    er = opt_mod("errors")
    if not er:
        print("errors module missing")
        return 1
    src = a.file
    text = sys.stdin.read() if src in (None, "-") else Path(src).read_text(encoding="utf-8", errors="replace")
    hs = er.hints(text) or []
    print("\n".join("HINT: " + h for h in hs) if hs else "no known error pattern found - read the first error line and fix it")
    return 0


def cmd_snippets(kinds, a) -> int:
    root = HERE / "snippets"
    files = sorted(root.rglob("*.md")) if root.exists() else []
    if not a.topic:
        print("Recipes (appforge snippets <name>):")
        for f in files:
            first = f.read_text(encoding="utf-8", errors="replace").splitlines()[:1]
            print(f"  {f.relative_to(root).as_posix()[:-3]:40} {first[0].lstrip('# ') if first else ''}")
        return 0
    q = a.topic.lower().replace("\\", "/")
    hits = [f for f in files if q in f.relative_to(root).as_posix().lower()]
    if not hits:
        print(f"no recipe matches {a.topic!r}; run appforge snippets for the list")
        return 1
    for f in hits[:3]:
        print(f"===== {f.relative_to(root).as_posix()} =====")
        print(f.read_text(encoding="utf-8", errors="replace"))
    return 0


def cmd_release(kinds, a) -> int:
    d = Path(a.dir or ".").resolve()
    m = detect_kind(d, kinds, getattr(a, "kind", None))
    if not m:
        print("[appforge] unknown project kind")
        return 1
    st = read_stamp(d)
    if not (st and st.get("hash") == source_hash(d) and st.get("results", {}).get("verdict") == "PASS"):
        if cmd_verify(kinds, a) != 0:
            print("RELEASE REFUSED: verify did not pass.")
            return 1
    name = project_meta(d).get("name") or d.name
    if m.KIND.startswith("android"):
        mod, fn, args = opt_mod("android_release"), "build_release", (d, {})
    else:
        mod, fn, args = opt_mod("win_package"), "package", (d, m.KIND, name)
    if not mod:
        print("release module missing")
        return 1
    r = call(mod, fn, *args, default_ok=False)
    show("release", r)
    for x in r.artifacts:
        print("RELEASE ARTIFACT: " + str(x))
    return 0 if r.ok else 1


def cmd_polish(kinds, a) -> int:
    d = Path(a.dir or ".").resolve()
    m = detect_kind(d, kinds, getattr(a, "kind", None))
    po = opt_mod("polish")
    if not po:
        print("polish module missing")
        return 1
    r = call(po, "check", d, m.KIND if m else "unknown")
    show("polish", r)
    print(r.log)
    return 0


def cmd_detect(kinds, a) -> int:
    d = Path(a.dir or ".").resolve()
    m = detect_kind(d, kinds)
    print(m.KIND if m else "unknown")
    return 0 if m else 1


def cmd_doctor(kinds, a) -> int:
    tc = opt_mod("toolchains")
    if not tc:
        print("toolchains module missing")
        return 1
    r = call(tc, "doctor", bool(a.fix), default_ok=False)
    show("doctor", r)
    print(r.log)
    return 0 if r.ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="appforge", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("kinds")
    g = sub.add_parser("guide"); g.add_argument("kind", nargs="?")
    n = sub.add_parser("new"); n.add_argument("kind"); n.add_argument("name"); n.add_argument("--dir")
    for nm in ("verify", "install", "demands", "detect"):
        p = sub.add_parser(nm); p.add_argument("dir", nargs="?"); p.add_argument("--kind")
        p.add_argument("--serial")
    ia = sub.add_parser("install-apk"); ia.add_argument("apk"); ia.add_argument("--serial")
    dc = sub.add_parser("doctor"); dc.add_argument("--fix", action="store_true")
    pl = sub.add_parser("plan"); pl.add_argument("text", nargs="*"); pl.add_argument("--dir")
    ex = sub.add_parser("explain"); ex.add_argument("file", nargs="?")
    sn = sub.add_parser("snippets"); sn.add_argument("topic", nargs="?")
    for nm in ("release", "polish"):
        p = sub.add_parser(nm); p.add_argument("dir", nargs="?"); p.add_argument("--kind"); p.add_argument("--serial")
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        print("\n" + LAW)
        return 2
    kinds = load_kinds()
    fn = {"kinds": cmd_kinds, "guide": cmd_guide, "new": cmd_new, "verify": cmd_verify,
          "install": cmd_install, "install-apk": cmd_install_apk, "demands": cmd_demands,
          "detect": cmd_detect, "doctor": cmd_doctor, "plan": cmd_plan, "explain": cmd_explain,
          "snippets": cmd_snippets, "release": cmd_release, "polish": cmd_polish}[a.cmd]
    return fn(kinds, a)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    sys.exit(main())
