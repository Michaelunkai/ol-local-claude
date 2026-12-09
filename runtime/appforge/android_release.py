"""appforge Android release builder: signed release APK (+ AAB best-effort).

    python android_release.py <project dir> [--bump]

build_release(d, opts) -> Result. Never edits the user's Gradle files except the optional
versionCode/versionName bump (opts["bump"] or --bump). Keystores live in
state/keystores/<applicationId>.jks with the password in <applicationId>.properties next to it.
Passwords are never printed.
"""
from __future__ import annotations

import argparse
import os
import re
import secrets
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common import Result, run, tool_env, sdk_tool, tail, STATE  # noqa: E402

KS_DIR = STATE / "keystores"
KS_ALIAS = "release"
KS_PASS_ENV = "AF_RELEASE_KS_PASS"
GRADLE_TIMEOUT = 1500

_CODE_RE = re.compile(r"(versionCode\s*=?\s*)(\d+)")
_NAME_RE = re.compile(r"""(versionName\s*=?\s*)(["'])([^"'\n]*)\2""")
_APPID_RE = re.compile(r"""applicationId\s*[=(]?\s*["']([\w.]+)["']""")


def _gradle_file(d: Path) -> Path | None:
    for rel in ("app/build.gradle.kts", "app/build.gradle"):
        p = Path(d) / rel
        if p.exists():
            return p
    return None


def read_version(d: Path) -> tuple[int, str] | None:
    """(versionCode, versionName) from app/build.gradle(.kts) (Groovy or Kotlin DSL)."""
    g = _gradle_file(d)
    if not g:
        return None
    txt = g.read_text(encoding="utf-8", errors="replace")
    mc, mn = _CODE_RE.search(txt), _NAME_RE.search(txt)
    if not mc or not mn:
        return None
    return int(mc.group(2)), mn.group(3)


def next_version_name(name: str) -> str:
    """'1.0' -> '1.1', '2.3.9' -> '2.3.10', '1' -> '1.1', 'beta' -> 'beta.1'."""
    parts = name.split(".")
    if parts and parts[-1].isdigit():
        parts[-1] = str(int(parts[-1]) + 1)
        return ".".join(parts)
    return name + ".1"


def bump_version(d: Path) -> tuple[tuple[int, str], tuple[int, str]]:
    """Increment versionCode by 1 and bump the last versionName component. Writes the file.
    Returns (old, new) as (code, name). Raises ValueError if the version is not parseable."""
    g = _gradle_file(d)
    if not g:
        raise ValueError("app/build.gradle(.kts) not found")
    txt = g.read_text(encoding="utf-8", errors="replace")
    mc, mn = _CODE_RE.search(txt), _NAME_RE.search(txt)
    if not mc or not mn:
        raise ValueError("versionCode/versionName not found in " + g.name)
    old = (int(mc.group(2)), mn.group(3))
    new = (old[0] + 1, next_version_name(old[1]))
    txt = _CODE_RE.sub(lambda m: m.group(1) + str(new[0]), txt, count=1)
    txt = _NAME_RE.sub(lambda m: m.group(1) + m.group(2) + new[1] + m.group(2), txt, count=1)
    g.write_text(txt, encoding="utf-8", newline="")
    return old, new


def application_id(d: Path) -> str | None:
    g = _gradle_file(d)
    if not g:
        return None
    m = _APPID_RE.search(g.read_text(encoding="utf-8", errors="replace"))
    return m.group(1) if m else None


# ---- keystore + properties -------------------------------------------------------------
def _read_props(p: Path) -> dict:
    out = {}
    for ln in p.read_text(encoding="utf-8").splitlines():
        if "=" in ln and not ln.lstrip().startswith("#"):
            k, v = ln.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def _keytool() -> str | None:
    kt = shutil.which("keytool", path=tool_env()["PATH"])
    return kt


def ensure_keystore(pkg: str, app_name: str, ks_dir: Path = KS_DIR) -> tuple[Path, dict]:
    """Create <ks_dir>/<pkg>.jks once (RSA 2048, 10000 days) with a random password stored in
    <pkg>.properties. Reuses the existing keystore on later calls. Returns (jks, props)."""
    ks_dir = Path(ks_dir)
    ks_dir.mkdir(parents=True, exist_ok=True)
    jks = ks_dir / f"{pkg}.jks"
    props_p = ks_dir / f"{pkg}.properties"
    if jks.exists() and props_p.exists():
        return jks, _read_props(props_p)
    kt = _keytool()
    if not kt:
        raise RuntimeError("keytool not found (JAVA_HOME/bin missing)")
    pw = secrets.token_hex(16)
    cn = re.sub(r"[,=+<>#;\"\\]", " ", app_name).strip() or pkg
    if jks.exists():
        jks.unlink()
    rc, out = run([kt, "-genkeypair", "-keystore", str(jks), "-storetype", "PKCS12",
                   "-storepass", pw, "-keypass", pw, "-alias", KS_ALIAS, "-keyalg", "RSA",
                   "-keysize", "2048", "-validity", "10000",
                   "-dname", f"CN={cn}, OU=appforge, O=appforge, C=US", "-noprompt"], timeout=120)
    if rc != 0 or not jks.exists():
        raise RuntimeError("keytool failed: " + out.replace(pw, "***")[-400:])
    props = {"storeFile": str(jks), "storePassword": pw, "keyAlias": KS_ALIAS, "keyPassword": pw}
    props_p.write_text("".join(f"{k}={v}\n" for k, v in props.items()), encoding="utf-8")
    return jks, props


# ---- build -----------------------------------------------------------------------------
def _find_outputs(d: Path, pattern: str) -> list[Path]:
    base = Path(d) / "app" / "build" / "outputs"
    return sorted(base.rglob(pattern), key=lambda p: p.stat().st_mtime, reverse=True) if base.exists() else []


def _cert_sha256(apksigner: str, apk: Path, env: dict) -> tuple[bool, str, str]:
    rc, out = run([apksigner, "verify", "--print-certs", str(apk)], env=env, timeout=120)
    m = re.search(r"certificate SHA-256 digest:\s*([0-9a-fA-F]{64})", out)
    ok = rc == 0 and m is not None
    return ok, (m.group(1).lower() if m else ""), out


def build_release(d: Path, opts: dict | None = None) -> Result:
    opts = opts or {}
    d = Path(d).resolve()
    gradlew = d / "gradlew.bat"
    if not gradlew.exists():
        return Result(False, "gradlew.bat missing - not a Gradle Android project")
    pkg = application_id(d)
    if not pkg:
        return Result(False, "applicationId not found in app/build.gradle(.kts)")
    slug = pkg.split(".")[-1]
    bumped = None
    if opts.get("bump"):
        try:
            bumped = bump_version(d)
        except ValueError as e:
            return Result(False, f"version bump failed: {e}")
    ver = read_version(d)
    if not ver:
        return Result(False, "versionCode/versionName not parseable in app/build.gradle(.kts)")
    vcode, vname = ver
    app_name = (opts.get("name") or slug)

    try:
        jks, props = ensure_keystore(pkg, app_name)
    except RuntimeError as e:
        return Result(False, f"keystore setup failed: {e}")
    env = tool_env({KS_PASS_ENV: props["storePassword"]})

    rc, out = run(["cmd", "/c", str(gradlew.resolve()), "assembleRelease", "--console=plain"],
                  cwd=d, env=env, timeout=GRADLE_TIMEOUT)
    if rc != 0:
        return Result(False, f"gradle assembleRelease failed (rc {rc}); see log for the real error",
                      tail(out), details={"versionCode": vcode, "versionName": vname})
    unsigned = [p for p in _find_outputs(d, "*.apk") if "release" in p.parts and "unsigned" in p.name] or \
               [p for p in _find_outputs(d, "*-release*.apk")]
    if not unsigned:
        return Result(False, "assembleRelease produced no release APK", tail(out))
    src = unsigned[0]

    zipalign, apksigner = sdk_tool("zipalign"), sdk_tool("apksigner")
    if not zipalign or not apksigner:
        return Result(False, "zipalign/apksigner not found in Android build-tools")
    aligned = src.with_name(f"{slug}-aligned.apk")
    rc, zout = run([zipalign, "-p", "-f", "4", str(src), str(aligned)], env=env, timeout=300)
    if rc != 0:
        return Result(False, "zipalign failed", tail(zout))

    rel = d / "release"
    rel.mkdir(exist_ok=True)
    apk = rel / f"{slug}-{vname}.apk"
    rc, sout = run([apksigner, "sign", "--ks", str(jks), "--ks-key-alias", props["keyAlias"],
                    "--ks-pass", f"env:{KS_PASS_ENV}", "--key-pass", f"env:{KS_PASS_ENV}",
                    "--out", str(apk), str(aligned)], env=env, timeout=300)
    aligned.unlink(missing_ok=True)
    if rc != 0 or not apk.exists():
        return Result(False, "apksigner sign failed", tail(sout.replace(props["storePassword"], "***")))

    ok, sha, vout = _cert_sha256(apksigner, apk, env)
    if not ok:
        return Result(False, "apksigner verify failed", tail(vout))

    details = {"apk": str(apk), "versionCode": vcode, "versionName": vname, "package": pkg,
               "cert_sha256": sha}
    if bumped:
        details["bumped_from"] = {"versionCode": bumped[0][0], "versionName": bumped[0][1]}
    artifacts = [str(apk)]

    # AAB best-effort (does not affect ok)
    rc, bout = run(["cmd", "/c", str(gradlew.resolve()), "bundleRelease", "--console=plain"],
                   cwd=d, env=env, timeout=GRADLE_TIMEOUT)
    aabs = [p for p in _find_outputs(d, "*.aab") if "release" in p.parts]
    if rc == 0 and aabs:
        aab_out = rel / f"{slug}-{vname}.aab"
        jsign = shutil.which("jarsigner", path=env["PATH"])
        signed = False
        if jsign:
            jrc, jout = run([jsign, "-keystore", str(jks), "-storetype", "PKCS12",
                             "-storepass:env", KS_PASS_ENV, "-keypass:env", KS_PASS_ENV,
                             "-signedjar", str(aab_out), str(aabs[0]), KS_ALIAS],
                            env=env, timeout=300)
            signed = jrc == 0 and aab_out.exists()
            details["aab_signed"] = signed
            if not signed:
                details["aab_error"] = tail(jout.replace(props["storePassword"], "***"), 800)
        if signed:
            artifacts.append(str(aab_out))
    else:
        details["aab"] = "bundleRelease not built" + (": " + tail(bout, 400) if rc != 0 else "")

    try:
        import importlib
        ins = importlib.import_module("apk_inspect")
        ir = ins.inspect(apk)
        details["inspect"] = {"ok": ir.ok, "summary": ir.summary}
    except Exception as e:  # noqa: BLE001
        details["inspect"] = {"ok": None, "summary": f"apk_inspect unavailable: {e!r}"}

    summary = f"signed release {apk.name} versionCode={vcode} versionName={vname} cert_sha256={sha}"
    return Result(True, summary, tail(out, 2000), artifacts=artifacts, details=details)


def _cli(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build a signed Android release APK")
    ap.add_argument("dir")
    ap.add_argument("--bump", action="store_true", help="increment versionCode/versionName first")
    a = ap.parse_args(argv)
    r = build_release(Path(a.dir), {"bump": a.bump})
    print(("PASS " if r.ok else "FAIL ") + r.summary)
    for x in r.artifacts:
        print("ARTIFACT " + str(x))
    if not r.ok and r.log:
        print(tail(r.log, 2500))
    insp = r.details.get("inspect")
    if insp:
        print(f"APK_INSPECT ok={insp.get('ok')}: {insp.get('summary')}")
    if r.details.get("aab_error"):
        print("AAB " + r.details["aab_error"][:300])
    return 0 if r.ok else 1


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    sys.exit(_cli())
