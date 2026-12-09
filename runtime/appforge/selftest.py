"""appforge selftest: every kind -> new + DEMANDS + verify (+ install + uninstall with --install).
Usage: python selftest.py [kind ...] [--install] [--keep]
Prints a matrix; exit 0 only if every selected kind passes."""
from __future__ import annotations

import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "_scratch" / "selftest"
DEMAND = {  # kind -> DEMANDS.md line that must PASS for the stock template
    "android-compose": '- [ ] Title on screen | ui: "{name}"',
    "android-java": '- [ ] Title on screen | ui: "{name}"',
    "android-webview": '- [ ] Title on screen | ui: "{name}"',
    "python-gui": '- [ ] Title on screen | ui: "{name}"',
    "dotnet-winforms": '- [ ] Title on screen | ui: "{name}"',
    "web-app": '- [ ] Title on screen | ui: "{name}"',
    "web-react": '- [ ] Title on screen | ui: "{name}"',
    "web-game": '- [ ] Title on screen | ui: "{name}"',
    "electron-app": '- [ ] Title on screen | ui: "{name}"',
    "python-qt": '- [ ] Title on screen | ui: "{name}"',
    "java-gui": '- [ ] Title on screen | ui: "{name}"',
    "dotnet-wpf": '- [ ] Title on screen | ui: "{name}"',
    "flutter-app": '- [ ] Title on screen | ui: "{name}"',
    "python-game": '- [ ] Game runs | out: "score="',
    "python-web": '- [ ] Home page | ui: "{name}"',
    "node-server": '- [ ] Health | out: "(?i)health"',
    "ps-module": '- [ ] Help | out: "SYNOPSIS"',
}
CLI_DEMAND = '- [ ] Help text | out: "(?i)usage|commands|help"'


def sh(args, timeout=2400):
    t = time.time()
    p = subprocess.run([sys.executable, str(HERE / "appforge.py")] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or ""), time.time() - t


def kinds():
    rc, out, _ = sh(["kinds"])
    return [ln.split()[0] for ln in out.splitlines() if ln.strip() and not ln.startswith("[")]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    do_install = "--install" in sys.argv
    sel = args or kinds()
    rows = []
    for k in sel:
        name = "Forge Self " + "".join(w.capitalize() for w in k.split("-"))
        d = OUT / k
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
        d.parent.mkdir(parents=True, exist_ok=True)
        rc, out, t1 = sh(["new", k, name, "--dir", str(d)])
        if rc != 0:
            rows.append((k, "NEW-FAIL", "", f"{t1:.0f}s", out[-600:]))
            continue
        line = DEMAND.get(k, CLI_DEMAND).format(name=name)
        with open(d / "DEMANDS.md", "a", encoding="utf-8") as f:
            f.write(line + "\n")
        rc, out, t2 = sh(["verify", str(d)])
        v = "PASS" if rc == 0 else "FAIL"
        inst = ""
        tail = "" if rc == 0 else "\n".join([ln for ln in out.splitlines() if "FAIL" in ln][:8])
        if rc == 0 and do_install:
            rc2, out2, t3 = sh(["install", str(d)])
            inst = "INSTALLED" if rc2 == 0 else "INSTALL-FAIL"
            if rc2 != 0:
                tail = "\n".join(out2.splitlines()[-12:])
            # cleanup via the kind's rollback (uninstall)
            sys.path.insert(0, str(HERE))
            try:
                import appforge as af  # noqa
                m = af.load_kinds()[k]
                if hasattr(m, "rollback"):
                    m.rollback(d, {})
            except Exception as e:  # noqa: BLE001
                tail += f"\ncleanup error {e!r}"
        rows.append((k, v, inst, f"{t2:.0f}s", tail))
    print("\n=== appforge selftest ===")
    for k, v, inst, t, tail in rows:
        print(f"{k:18} {v:9} {inst:13} {t}")
        if tail:
            print("   " + tail.replace("\n", "\n   "))
    bad = [r for r in rows if r[1] != "PASS" or r[2] == "INSTALL-FAIL"]
    print(f"{len(rows) - len(bad)}/{len(rows)} OK")
    if "--keep" not in sys.argv:
        pass
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
