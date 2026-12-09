"""appforge android_device: the phone layer (adb). Python 3.10+ stdlib, PIL optional.

Every public function returns Result (or a plain value where the contract says so) and never raises.
CLI:  python android_device.py devices | read <pkg> | flow <pkg> "<steps>" | check <apk>

Failure this guards against: an app installs fine but its launcher screen is EMPTY. launch_and_read()
therefore fails with an actionable message unless the foreground app shows real UI.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Result, run, adb_path, sdk_tool, STATE, tail  # noqa: E402

ADB_TIMEOUT = 60
REMOTE_TMP = "/sdcard"
EVIDENCE_DIR = STATE / "evidence" / "android"
BACKUP_DIR = STATE / "backups"
LOCK_RE = re.compile(r"isKeyguardShowing=true|mShowingLockscreen=true|mDreamingLockscreen=true"
                     r"|mKeyguardShowing=true|isStatusBarKeyguardShowing=true")


# ---------------------------------------------------------------- low level adb
def _adb(serial, args, timeout=ADB_TIMEOUT):
    cmd = [adb_path()]
    if serial:
        cmd += ["-s", serial]
    return run(cmd + list(args), timeout=timeout)


def _sh(serial, cmd, timeout=ADB_TIMEOUT):
    return _adb(serial, ["shell", cmd], timeout=timeout)


# ---------------------------------------------------------------- devices
def parse_devices_output(text: str) -> list[dict]:
    """Parse `adb devices -l` output into dicts (pure, no adb call)."""
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        d = {"serial": parts[0], "state": parts[1], "model": "", "product": "", "device": "", "hwid": ""}
        for p in parts[2:]:
            if ":" in p:
                k, v = p.split(":", 1)
                if k in ("model", "product", "device"):
                    d[k] = v
        # mDNS names look like adb-<HWSERIAL>-<suffix>._adb-tls-connect._tcp
        m = re.search(r"adb-([A-Za-z0-9]+)-", d["serial"])
        if m:
            d["hwid"] = m.group(1)
        out.append(d)
    return out


def dedupe_devices(devs: list[dict]) -> list[dict]:
    """One entry per physical phone. Identity = hardware serial (hwid) when known, else model+product.
    Preference inside a group: state 'device', then plain ip:port serials over mDNS names."""
    groups: dict = {}
    order: list = []
    hw_by_model = {(d.get("model"), d.get("product")): d["hwid"] for d in devs if d.get("hwid")}
    for d in devs:
        if not d.get("hwid") and (d.get("model"), d.get("product")) in hw_by_model:
            d = dict(d, hwid=hw_by_model[(d.get("model"), d.get("product"))])
        key = ("hw", d["hwid"]) if d.get("hwid") else \
            (("mp", d.get("model", ""), d.get("product", "")) if d.get("model") or d.get("product")
             else ("s", d["serial"]))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(d)

    def rank(d):
        return (d.get("state") != "device", "._" in d["serial"], d["serial"])

    return [sorted(groups[k], key=rank)[0] for k in order]


def _getprop_hwid(serial):
    rc, out = _sh(serial, "getprop ro.serialno", timeout=15)
    v = (out or "").strip().splitlines()
    v = v[-1].strip() if v else ""
    return v if rc == 0 and v and " " not in v and "error" not in v.lower() else ""


def devices() -> list[dict]:
    """Deduped phones: [{serial,state,model,product,device,hwid}]. Empty list on any failure."""
    try:
        _, out = run([adb_path(), "devices", "-l"], timeout=30)
        devs = dedupe_devices(parse_devices_output(out))
        for d in devs:
            if d["state"] == "device" and not d["hwid"]:
                d["hwid"] = _getprop_hwid(d["serial"])
        return dedupe_devices(devs)
    except Exception:  # noqa: BLE001
        return []


def _mdns_endpoints() -> list[str]:
    _, out = run([adb_path(), "mdns", "services"], timeout=30)
    eps = []
    for line in (out or "").splitlines():
        if "_adb-tls-connect" in line:
            m = re.search(r"(\d{1,3}(?:\.\d{1,3}){3}:\d+)", line)
            if m and m.group(1) not in eps:
                eps.append(m.group(1))
    return eps


def _healthy(serial) -> bool:
    rc, out = _sh(serial, "echo ok", timeout=15)
    return rc == 0 and "ok" in (out or "")


def pick_serial(serial=None) -> str | None:
    """Arg, then env AF_SERIAL, else first healthy deduped phone. If none: mDNS discovery + adb connect."""
    try:
        if serial:
            return serial if _healthy(serial) else None
        env = os.environ.get("AF_SERIAL")
        if env:
            return env if _healthy(env) else None
        for attempt in range(2):
            for d in devices():
                if d["state"] == "device" and _healthy(d["serial"]):
                    return d["serial"]
            if attempt == 0:
                for ep in _mdns_endpoints():
                    run([adb_path(), "connect", ep], timeout=20)
                time.sleep(1)
        return None
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- apk
def package_of(apk) -> str:
    """Package name from the APK manifest via aapt2 (fallback aapt). '' if unknown."""
    for tool in (sdk_tool("aapt2"), sdk_tool("aapt")):
        if not tool:
            continue
        _, out = run([tool, "dump", "badging", str(apk)], timeout=120)
        m = re.search(r"package: name='([^']+)'", out or "")
        if m:
            return m.group(1)
    return ""


def _installed_paths(serial, pkg) -> list[str]:
    _, out = _sh(serial, f"pm path {pkg}", timeout=30)
    return re.findall(r"package:(\S+)", out or "")


# ---------------------------------------------------------------- wake / lock
def _locked(serial) -> bool:
    _, out = _sh(serial, "dumpsys window", timeout=40)
    return bool(LOCK_RE.search(out or ""))


LOCKED_MSG = "phone is locked - unlock it (this tool never enters PINs)"


def wait_unlocked(serial) -> bool:
    """True when the phone is unlocked. If locked: print one line, then wake + poll every 3 s
    for up to env AF_UNLOCK_WAIT seconds (default 240). Never enters PINs or changes settings."""
    try:
        limit = int(os.environ.get("AF_UNLOCK_WAIT", "240"))
    except ValueError:
        limit = 240
    if not _locked(serial):
        return True
    print(f"[appforge] phone is LOCKED - unlock it now (waiting up to {limit} s)", flush=True)
    deadline = time.time() + limit
    while True:
        _sh(serial, "input keyevent KEYCODE_WAKEUP", timeout=15)
        time.sleep(3)
        if not _locked(serial):
            print("[appforge] phone unlocked, continuing", flush=True)
            return True
        if time.time() >= deadline:
            return False


def wake(serial) -> Result:
    try:
        _sh(serial, "input keyevent KEYCODE_WAKEUP", timeout=15)
        time.sleep(0.5)
        if _locked(serial):
            return Result(False, "phone is locked - unlock it (this tool never enters PINs)",
                          details={"locked": True, "serial": serial})
        return Result(True, "awake", details={"locked": False, "serial": serial})
    except Exception as e:  # noqa: BLE001
        return Result(False, f"wake failed: {e!r}", details={"serial": serial})


# ---------------------------------------------------------------- backup / install
def backup_existing(serial, pkg) -> str | None:
    """If pkg is installed, pull its base.apk to STATE/backups. Returns path or None.
    Split-APK apps: only base.apk is saved (see report gaps)."""
    try:
        paths = _installed_paths(serial, pkg)
        if not paths:
            return None
        remote = ([p for p in paths if p.endswith("base.apk")] or paths)[0]
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        dest = BACKUP_DIR / f"{pkg}-{time.strftime('%Y%m%d-%H%M%S')}.apk"
        rc, out = _adb(serial, ["pull", remote, str(dest)], timeout=300)
        return str(dest) if rc == 0 and dest.exists() else None
    except Exception:  # noqa: BLE001
        return None


def install(serial, apk) -> Result:
    try:
        apk = str(apk)
        rc, out = _adb(serial, ["install", "-r", "-t", "-d", apk], timeout=300)
        if "Success" in out:
            return Result(True, "installed", log=tail(out), artifacts=[apk])
        if "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in out:
            pkg = package_of(apk)
            if pkg:
                _adb(serial, ["uninstall", pkg], timeout=120)
            rc, out = _adb(serial, ["install", "-r", "-t", "-d", apk], timeout=300)
            if "Success" in out:
                return Result(True, "installed after uninstall (signature changed, old app data gone)",
                              log=tail(out), artifacts=[apk])
        m = re.search(r"Failure \[(.*?)\]", out or "")
        reason = m.group(1) if m else (tail(out, 400) or f"adb rc {rc}")
        return Result(False, f"install failed: {reason}", log=tail(out), artifacts=[apk])
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install error: {e!r}")


# ---------------------------------------------------------------- UI tree
def _bounds(s):
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", s or "")
    return tuple(int(x) for x in m.groups()) if m else None


def parse_ui_xml(xml_text: str, pkg: str | None = None) -> list[dict]:
    """uiautomator dump XML -> flat node list. Filters to package `pkg` when given.
    Each node: text, desc (content-desc), rid, cls, clickable (bool), bounds (x1,y1,x2,y2)|None, package."""
    text = xml_text or ""
    i = min([x for x in (text.find("<?xml"), text.find("<hierarchy")) if x >= 0] or [-1])
    if i < 0:
        return []
    try:
        root = ET.fromstring(text[i:])
    except ET.ParseError:
        return []
    nodes = []
    for n in root.iter("node"):
        a = n.attrib
        node = {"text": a.get("text", ""), "desc": a.get("content-desc", ""),
                "rid": a.get("resource-id", ""), "cls": a.get("class", ""),
                "clickable": a.get("clickable") == "true", "bounds": _bounds(a.get("bounds")),
                "package": a.get("package", "")}
        if pkg is None or node["package"] == pkg:
            nodes.append(node)
    return nodes


def _pkg_texts(nodes) -> list[str]:
    seen, out = set(), []
    for n in nodes:
        for t in (n["text"], n["desc"]):
            t = t.strip()
            if t and t not in seen:
                seen.add(t)
                out.append(t)
    return out


def dump_ui(serial, pkg=None) -> tuple[list[dict] | None, str]:
    """Fresh uiautomator dump -> (nodes, error). nodes None on failure."""
    try:
        if not wait_unlocked(serial):
            return None, LOCKED_MSG
        remote = f"{REMOTE_TMP}/af_ui_{os.getpid()}.xml"
        local = STATE / "tmp" / f"af_ui_{os.getpid()}.xml"
        local.parent.mkdir(parents=True, exist_ok=True)
        err = ""
        for _ in range(2):
            rc, out = _sh(serial, f"uiautomator dump {remote}", timeout=40)
            if rc == 0 and remote and "rror" not in (out or "").split("\n")[-1]:
                rc2, _o = _adb(serial, ["pull", remote, str(local)], timeout=30)
                _sh(serial, f"rm -f {remote}", timeout=15)
                if rc2 == 0 and local.exists():
                    return parse_ui_xml(local.read_text(encoding="utf-8", errors="replace"), pkg), ""
                err = "pull of UI dump failed"
            else:
                err = tail(out, 300) or "uiautomator dump failed"
            time.sleep(1)
        return None, err
    except Exception as e:  # noqa: BLE001
        return None, repr(e)


def screenshot(serial, pkg, tag="launch") -> str:
    try:
        remote = f"{REMOTE_TMP}/af_shot_{os.getpid()}.png"
        _sh(serial, f"screencap -p {remote}", timeout=40)
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        dest = EVIDENCE_DIR / f"{pkg}-{tag}-{time.strftime('%Y%m%d-%H%M%S')}.png"
        rc, _o = _adb(serial, ["pull", remote, str(dest)], timeout=60)
        _sh(serial, f"rm -f {remote}", timeout=15)
        return str(dest) if rc == 0 and dest.exists() else ""
    except Exception:  # noqa: BLE001
        return ""


def blank_fraction(png) -> float | None:
    """Share of the most common colour in a 64x64 downscale. None if PIL missing or unreadable."""
    try:
        from PIL import Image  # optional
    except Exception:  # noqa: BLE001
        return None
    try:
        im = Image.open(png).convert("RGB").resize((64, 64))
        colors = im.getcolors(1 << 20)
        total = sum(c for c, _ in colors)
        return max(c for c, _ in colors) / total if total else None
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- process / logs
def _pid(serial, pkg):
    rc, out = _sh(serial, f"pidof {pkg}", timeout=20)
    if rc == 0 and (out or "").strip():
        return out.split()[0]
    _, out = _sh(serial, "ps -A", timeout=30)
    for ln in (out or "").splitlines():
        cols = ln.split()
        if len(cols) >= 2 and cols[-1] == pkg:
            return cols[1]
    return None


def _foreground(serial, pkg) -> bool:
    _, out = _sh(serial, "dumpsys activity activities", timeout=40)
    for ln in (out or "").splitlines():
        if re.search(r"mResumedActivity|topResumedActivity|mFocusedApp|ResumedActivity", ln) and pkg in ln:
            return True
    return False


def _start_launcher(serial, pkg):
    _, out = _sh(serial, f"cmd package resolve-activity --brief -c android.intent.category.LAUNCHER {pkg}",
                 timeout=30)
    comp = None
    for ln in reversed((out or "").splitlines()):
        ln = ln.strip()
        if "/" in ln and " " not in ln and not ln.startswith("priority"):
            comp = ln
            break
    if comp:
        rc, out = _sh(serial, f"am start -W -n {comp}", timeout=60)
        if rc == 0 and "Error" not in (out or "") and "Exception" not in (out or ""):
            return True, comp
    rc, out = _sh(serial, f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1", timeout=60)
    ok = rc == 0 and "No activities found" not in (out or "") and "aborted" not in (out or "")
    return ok, ("monkey" if ok else tail(out or "no output", 300))


def _logcat(serial) -> str:
    _, out = _adb(serial, ["logcat", "-d"], timeout=60)
    return out or ""


def crash_report(log_text: str, pkg: str) -> str:
    """AndroidRuntime FATAL EXCEPTION blocks that belong to pkg, plus ANR lines. '' if none."""
    blocks, cur = [], None
    for ln in (log_text or "").splitlines():
        if "FATAL EXCEPTION" in ln:
            cur = [ln]
            blocks.append(cur)
        elif cur is not None:
            if "AndroidRuntime" in ln:
                cur.append(ln)
            else:
                cur = None
    keep = [b for b in blocks if any(pkg in ln for ln in b)]
    lines = ["\n".join(b) for b in keep]
    lines += [ln for ln in (log_text or "").splitlines() if f"ANR in {pkg}" in ln]
    return tail("\n".join(lines), 3000) if lines else ""


def crash_summary(crash: str, pkg: str) -> tuple[str, str]:
    """(root cause, first app frame). Root = deepest 'Caused by: X: msg', else first exception line.
    Frame = first stack frame inside pkg, as 'file:line' when logcat gives it."""
    lines = [re.sub(r"^.*?AndroidRuntime:\s*", "", ln).strip() for ln in (crash or "").splitlines()]
    causes = [ln for ln in lines if ln.startswith("Caused by:")]
    if causes:
        root = causes[-1][len("Caused by:"):].strip()
    else:
        root = next((ln for ln in lines if re.match(r"[\w.$]+(?:Exception|Error)\b", ln)), "")
    frame = ""
    for ln in lines:
        m = re.match(r"at ([\w.$<>]+)\(([^)]*)\)", ln)
        if m and pkg and m.group(1).startswith(pkg):
            frame = f"{m.group(1)}({m.group(2)})"
            break
    return root[:300], frame


def wait_foreground(serial, pkg, timeout) -> bool:
    """Poll the foreground check every 1 s for up to `timeout` seconds."""
    deadline = time.time() + timeout
    while True:
        if _foreground(serial, pkg):
            return True
        if time.time() >= deadline:
            return False
        time.sleep(1)


def wait_for_pkg_nodes(serial, pkg, timeout=8):
    """Poll uiautomator until >=1 node of pkg appears. Returns (nodes, err)."""
    deadline = time.time() + timeout
    while True:
        nodes, err = dump_ui(serial, pkg)
        if nodes:
            return nodes, ""
        if time.time() >= deadline:
            return nodes, err
        time.sleep(1)


# ---------------------------------------------------------------- read / launch
def launch_and_read(serial, pkg, wait=6) -> Result:
    try:
        serial = serial or pick_serial()
        if not serial:
            return Result(False, "no phone connected: enable wireless debugging on the phone")
        if not pkg:
            return Result(False, "no package name: pass the package explicitly")
        base = {"serial": serial, "package": pkg, "locked": False}

        w = wake(serial)
        if w.details.get("locked") and not wait_unlocked(serial):
            base["locked"] = True
            return Result(False, LOCKED_MSG, details=base)

        _sh(serial, f"am force-stop {pkg}", timeout=30)
        _adb(serial, ["logcat", "-c"], timeout=30)
        ok, how = _start_launcher(serial, pkg)
        if not ok:
            return Result(False, f"could not start {pkg}: no launcher activity ({how})", details=base)
        time.sleep(wait)

        pid = _pid(serial, pkg)
        fg = wait_foreground(serial, pkg, wait + 8)
        if not fg and not _locked(serial):
            _start_launcher(serial, pkg)  # focus lost (notification / other app / slow start): relaunch once
            fg = wait_foreground(serial, pkg, wait + 8)
        if fg:
            nodes, derr = wait_for_pkg_nodes(serial, pkg, timeout=8)
        else:
            nodes, derr = dump_ui(serial, pkg)
        shot = screenshot(serial, pkg)
        crash = crash_report(_logcat(serial), pkg)
        locked_now = _locked(serial)

        texts = _pkg_texts(nodes) if nodes is not None else []
        clickables = sum(1 for n in (nodes or []) if n["clickable"])
        blank = blank_fraction(shot) if shot else None
        base.update({"pid": pid, "foreground": fg, "texts": texts, "nodes": len(nodes or []),
                     "clickables": clickables, "screenshot": shot, "crash": crash,
                     "launched_via": how, "blank_fraction": blank})

        if locked_now:
            base["locked"] = True
            return Result(False, "phone is locked - unlock it (this tool never enters PINs)", details=base)
        if crash:
            root, frame = crash_summary(crash, pkg)
            exc = root or "unknown exception (see details.crash)"
            if frame:
                exc += f" at {frame}"
            return Result(False, f"{pkg} CRASHED on launch: {exc}. Fix the exception in the app code "
                                 f"and rebuild (crash log in details.crash)", details=base)
        if not pid:
            return Result(False, f"{pkg} is not running after launch (it exited). Check the app's "
                                 f"entry activity and onCreate for errors", details=base)
        if not fg:
            return Result(False, f"{pkg} is running but NOT in the foreground (another window is on top or "
                                 f"the activity finished). Make MainActivity the LAUNCHER and keep it open",
                          details=base)
        if nodes is None:
            return Result(False, f"could not read the screen (uiautomator: {derr}). Retry; if it persists "
                                 f"the phone UI is busy", details=base)
        if not texts and clickables < 2:
            return Result(False, f"app launched but the screen is EMPTY: MainActivity shows no views - "
                                 f"set real UI content (layout with visible text and buttons)", details=base)
        if blank is not None and blank > 0.97:
            return Result(False, f"blank screen: {blank:.0%} of the screenshot is one colour. The UI draws "
                                 f"nothing visible - add real content", details=base)
        return Result(True, f"{pkg} running in foreground, {len(texts)} visible texts, "
                            f"{clickables} clickable", details=base)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"launch_and_read error: {e!r}", details={"package": pkg})


# ---------------------------------------------------------------- UI flow
_STEP_RE = re.compile(r'\s*(\w+)\s*(?:"((?:[^"\\]|\\.)*)"|\'([^\']*)\'|(\S+))?\s*$')
_SHELL_META = set('\\"\'`$&|;<>()*?[]{}!#~^')
OPS = {"tap", "type", "back", "wait", "expect", "scroll"}


def parse_steps(s: str) -> list[tuple[str, str]]:
    """'tap "Add"; type "Milk"; expect "Milk"' -> [('tap','Add'),('type','Milk'),('expect','Milk')].
    Raises ValueError on bad syntax (only this helper raises; ui_flow reports it as a Result)."""
    steps = []
    for part in re.findall(r'(?:"[^"]*"|\'[^\']*\'|[^;"\'])+', s or ""):
        part = part.strip()
        if not part:
            continue
        m = _STEP_RE.match(part)
        if not m:
            raise ValueError(f"bad step: {part!r}")
        op = m.group(1).lower()
        if op not in OPS:
            raise ValueError(f"unknown op {op!r} in {part!r} (use tap/type/back/wait/expect/scroll)")
        arg = next((g for g in m.group(2, 3, 4) if g is not None), "")
        if op == "type" and arg == "":
            raise ValueError(f"type needs text: {part!r}")
        steps.append((op, arg.replace('\\"', '"')))
    return steps


def _escape_input(text: str) -> str:
    if any(ord(c) > 127 for c in text):
        raise ValueError("non-ASCII text cannot be typed with `input text`")
    out = []
    for c in text:
        if c == " ":
            out.append("%s")
        elif c in _SHELL_META:
            out.append("\\" + c)
        else:
            out.append(c)
    return "".join(out)


def _find(nodes, arg):
    a = arg.strip().lower()
    best = None
    for n in nodes:
        if not n["bounds"]:
            continue
        for label in (n["text"], n["desc"]):
            lab = label.strip().lower()
            if not lab:
                continue
            score = 2 if lab == a else (1 if a and a in lab else 0)
            if score:
                key = (score, n["clickable"])
                if best is None or key > best[0]:
                    best = (key, n)
                break
    return best[1] if best else None


def ui_flow(serial, pkg, steps) -> Result:
    try:
        if isinstance(steps, str):
            steps = parse_steps(steps)
        serial = serial or pick_serial()
        if not serial:
            return Result(False, "no phone connected: enable wireless debugging on the phone")
        texts, nodes = [], []
        for i, (op, arg) in enumerate(steps):
            def fail(reason):
                return Result(False, f"step {i + 1} ({op} {arg!r}) failed: {reason}",
                              details={"texts": texts, "failed_step": i + 1, "reason": reason,
                                       "serial": serial, "package": pkg})
            if op == "wait":
                time.sleep(float(arg or 1))
                continue
            if op == "back":
                _sh(serial, "input keyevent 4", timeout=15)
                time.sleep(0.8)
                continue
            if op == "scroll":
                _, size = _sh(serial, "wm size", timeout=15)
                m = re.search(r"(\d+)x(\d+)", size or "")
                w, h = (int(m.group(1)), int(m.group(2))) if m else (1080, 2400)
                _sh(serial, f"input swipe {w // 2} {int(h * 0.75)} {w // 2} {int(h * 0.25)} 300", timeout=15)
                time.sleep(0.8)
                continue
            nodes, err = dump_ui(serial, pkg)
            if nodes is None:
                return fail(f"could not read screen: {err}")
            texts = _pkg_texts(nodes)
            if op == "tap":
                n = _find(nodes, arg)
                if not n:
                    return fail(f"no element with text/description {arg!r}; visible: {texts[:20]}")
                x1, y1, x2, y2 = n["bounds"]
                _sh(serial, f"input tap {(x1 + x2) // 2} {(y1 + y2) // 2}", timeout=15)
                time.sleep(0.8)
            elif op == "type":
                try:
                    txt = _escape_input(arg)
                except ValueError as e:
                    return fail(str(e))
                _sh(serial, f"input text {txt}", timeout=30)
                time.sleep(0.4)
            elif op == "expect":
                a = arg.lower()
                if not any(a in t.lower() for t in texts):
                    return fail(f"{arg!r} not on screen; visible: {texts[:20]}")
        final_nodes, _ = dump_ui(serial, pkg)
        if final_nodes is not None:
            texts = _pkg_texts(final_nodes)
        return Result(True, f"{len(steps)} steps passed", details={
            "texts": texts, "failed_step": None, "reason": "", "serial": serial, "package": pkg})
    except Exception as e:  # noqa: BLE001
        return Result(False, f"ui_flow error: {e!r}", details={"package": pkg})


# ---------------------------------------------------------------- orchestration
def rollback(details: dict, serial=None) -> Result:
    try:
        serial = serial or details.get("serial") or pick_serial()
        pkg = details.get("package", "")
        if not serial:
            return Result(False, "rollback: no phone connected")
        backup = details.get("backup")
        if backup and Path(backup).exists():
            rc, out = _adb(serial, ["install", "-r", "-d", str(backup)], timeout=300)
            if "Success" in out:
                return Result(True, f"rolled back: reinstalled previous {pkg} from {backup}")
            return Result(False, f"rollback install failed: {tail(out, 300)}")
        if details.get("existed"):
            return Result(False, f"rollback: {pkg} existed before but no backup was saved - NOT "
                                 f"uninstalled; restore it manually")
        rc, out = _adb(serial, ["uninstall", pkg], timeout=120)
        return Result("Success" in (out or ""), f"rolled back: uninstalled new app {pkg}",
                      log=tail(out))
    except Exception as e:  # noqa: BLE001
        return Result(False, f"rollback error: {e!r}")


def install_and_check(apk, serial=None, package=None) -> Result:
    try:
        apk = str(apk)
        if not Path(apk).exists():
            return Result(False, f"apk not found: {apk}")
        serial = pick_serial(serial)
        if not serial:
            return Result(False, "no phone connected: enable wireless debugging on the phone")
        pkg = package or package_of(apk)
        if not pkg:
            return Result(False, "could not read package name from the apk (aapt2 missing?)")
        existed = bool(_installed_paths(serial, pkg))
        backup = backup_existing(serial, pkg) if existed else None
        det = {"serial": serial, "package": pkg, "backup": backup, "existed": existed,
               "installed": False, "artifacts": [apk]}

        if not wait_unlocked(serial):
            return Result(False, LOCKED_MSG, details={**det, "locked": True})

        inst = install(serial, apk)
        if not inst.ok:
            return Result(False, inst.summary, log=inst.log, details=det, artifacts=[apk])
        det["installed"] = True

        read = launch_and_read(serial, pkg)
        det.update({k: v for k, v in read.details.items() if k not in ("serial", "package")})
        det["texts"] = read.details.get("texts", [])
        det["screenshot"] = read.details.get("screenshot", "")
        if not read.ok:
            rb = rollback(det, serial)
            return Result(False, f"{read.summary}. {rb.summary}", log=read.log, details=det,
                          artifacts=[apk])

        def runner(steps_str, _serial=serial, _pkg=pkg):
            try:
                return ui_flow(_serial, _pkg, parse_steps(steps_str))
            except ValueError as e:
                return Result(False, f"bad flow syntax: {e}")

        det["flow_runner"] = runner
        return Result(True, f"{pkg} installed, launched and shows {len(det['texts'])} visible texts",
                      artifacts=[apk], details=det)
    except Exception as e:  # noqa: BLE001
        return Result(False, f"install_and_check error: {e!r}")


# ---------------------------------------------------------------- CLI
def _emit(obj):
    if isinstance(obj, Result):
        d = obj.to_dict()
        d["details"] = {k: v for k, v in d["details"].items() if not callable(v)}
        obj = d
    print(json.dumps(obj, indent=1, ensure_ascii=False, default=str))
    return 0 if (not isinstance(obj, dict) or obj.get("ok", True)) else 1


def main(argv) -> int:
    if not argv:
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "devices":
            return _emit(devices())
        if cmd == "read" and rest:
            return _emit(launch_and_read(pick_serial(), rest[0]))
        if cmd == "flow" and len(rest) >= 2:
            serial = pick_serial()
            return _emit(ui_flow(serial, rest[0], rest[1]))
        if cmd == "check" and rest:
            return _emit(install_and_check(rest[0]))
    except ValueError as e:
        print(f"bad input: {e}")
        return 2
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
