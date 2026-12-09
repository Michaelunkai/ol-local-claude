"""appforge assets - automatic professional app icons for every new project.

make_icon(name, size) -> PIL RGBA image (rounded square, hash-derived gradient, white initials, soft shadow).
apply(d, kind, name) -> Result. Called by appforge.py cmd_new right after scaffold. NEVER raises.
Python 3.10+ stdlib + Pillow.
"""
from __future__ import annotations

import colorsys
import hashlib
import json
import os
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:
    from common import Result
except Exception:  # noqa: BLE001 - allow import outside appforge dir
    from dataclasses import dataclass, field

    @dataclass
    class Result:  # minimal fallback with the same shape
        ok: bool
        summary: str = ""
        log: str = ""
        artifacts: list = field(default_factory=list)
        details: dict = field(default_factory=dict)

FONT_CANDIDATES = ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/seguisb.ttf", "C:/Windows/Fonts/arialbd.ttf"]
DENSITIES = [("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)]
ICO_SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
WIN_GUI_KINDS = {"python-gui", "python-qt", "python-game", "dotnet-winforms", "dotnet-wpf", "electron-app", "java-gui"}
WEB_KINDS = {"web-app", "web-react", "web-game"}
SKIP_PARTS = {"build", "bin", "obj", ".gradle", "node_modules", ".git", "target"}


# ---------------------------------------------------------------- rendering

def _colors(name: str) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    h = hashlib.sha256((name or "app").encode("utf-8")).digest()
    hue = h[0] / 255.0
    c1 = colorsys.hsv_to_rgb(hue, 0.60, 0.93)
    c2 = colorsys.hsv_to_rgb((hue + 0.08 + (h[1] / 255.0) * 0.10) % 1.0, 0.74, 0.60)
    return tuple(int(c * 255) for c in c1), tuple(int(c * 255) for c in c2)


def _initials(name: str) -> str:
    parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+", name or "")
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    if parts:
        return parts[0][0].upper()
    return "A"


def _font(px: int):
    for p in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(p, px)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=px)
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def make_icon(name: str, size: int = 512) -> Image.Image:
    """Rounded-square app icon. Returns RGBA image of size x size."""
    S = max(16, int(size))
    pad = max(1, round(S * 0.06))           # room for the drop shadow
    body = S - 2 * pad
    radius = max(2, round(body * 0.22))
    c1, c2 = _colors(name)

    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # soft shadow
    sh_mask = Image.new("L", (S, S), 0)
    off = max(1, round(S * 0.025))
    ImageDraw.Draw(sh_mask).rounded_rectangle((pad, pad + off, pad + body - 1, pad + body - 1 + off), radius, fill=120)
    sh_mask = sh_mask.filter(ImageFilter.GaussianBlur(max(1.0, S * 0.025)))
    shadow = Image.new("RGBA", (S, S), (10, 12, 30, 0))
    shadow.putalpha(sh_mask)
    canvas = Image.alpha_composite(canvas, shadow)

    # diagonal-ish gradient body (top colour c1 -> bottom colour c2)
    grad = Image.linear_gradient("L").resize((body, body), Image.BILINEAR)
    fill = Image.composite(Image.new("RGB", (body, body), c2), Image.new("RGB", (body, body), c1), grad).convert("RGBA")
    mask = Image.new("L", (body, body), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, body - 1, body - 1), radius, fill=255)
    fill.putalpha(mask)
    # gloss: light top band
    gloss = Image.new("L", (body, body), 0)
    gd = ImageDraw.Draw(gloss)
    gd.rounded_rectangle((round(body * 0.04), round(body * 0.04), body - round(body * 0.04), round(body * 0.5)),
                         radius, fill=38)
    gloss = gloss.filter(ImageFilter.GaussianBlur(max(1.0, body * 0.02)))
    white = Image.new("RGBA", (body, body), (255, 255, 255, 0))
    white.putalpha(gloss)
    fill = Image.alpha_composite(fill, white)
    canvas.alpha_composite(fill, (pad, pad))

    # initials, centred, with a faint text shadow
    text = _initials(name)
    px = round(body * (0.44 if len(text) == 1 else 0.36))
    font = _font(px)
    cx, cy = pad + body / 2, pad + body / 2
    draw = ImageDraw.Draw(canvas)
    draw.text((cx, cy + S * 0.012), text, font=font, fill=(0, 0, 0, 80), anchor="mm")
    draw.text((cx, cy), text, font=font, fill=(255, 255, 255, 255), anchor="mm")
    return canvas


# ---------------------------------------------------------------- file helpers

def _png(name: str, px: int, path: Path, cache: dict) -> Path:
    if px not in cache:
        cache[px] = make_icon(name, px)
    path.parent.mkdir(parents=True, exist_ok=True)
    cache[px].save(path, "PNG")
    return path


def _ico(name: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    make_icon(name, 256).save(path, format="ICO", sizes=ICO_SIZES)
    return path


def _skipped(p: Path, root: Path) -> bool:
    try:
        return any(part.lower() in SKIP_PARTS for part in p.relative_to(root).parts[:-1])
    except ValueError:
        return True


def _rel(target: Path, base: Path) -> str:
    try:
        return os.path.relpath(target, base).replace("\\", "/")
    except ValueError:  # different drive
        return str(target).replace("\\", "/")


# ---------------------------------------------------------------- android

def _patch_application_tag(manifest: Path) -> bool:
    text = manifest.read_text(encoding="utf-8")
    m = re.search(r"<application\b[^>]*>", text, re.S)
    if not m:
        return False
    tag = m.group(0)
    add = []
    if not re.search(r"\sandroid:icon\s*=", tag):
        add.append('android:icon="@mipmap/ic_launcher"')
    if not re.search(r"\sandroid:roundIcon\s*=", tag):
        add.append('android:roundIcon="@mipmap/ic_launcher_round"')
    if not add:
        return False
    new_tag = tag[:-1].rstrip() + "\n        " + "\n        ".join(add) + ">"
    manifest.write_text(text[:m.start()] + new_tag + text[m.end():], encoding="utf-8")
    return True


def _fix_adaptive_refs(res: Path, name: str, cache: dict, written: list) -> None:
    """Adaptive icon XML (mipmap-anydpi*) referencing a drawable/mipmap that does not exist -> create it."""
    for xml in res.glob("mipmap-anydpi*/*.xml"):
        try:
            refs = set(re.findall(r"@(mipmap|drawable)/(\w+)", xml.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            continue
        for kind, ref in sorted(refs):
            if any(True for _ in res.glob(f"{kind}*/{ref}.*")):
                continue
            folder = "mipmap-xxxhdpi" if kind == "mipmap" else "drawable-nodpi"
            written.append(str(_png(name, 432, res / folder / f"{ref}.png", cache)))


def _android(d: Path, name: str, kind: str) -> Result:
    manifests = [p for p in d.rglob("AndroidManifest.xml") if not _skipped(p, d)]
    main = manifests[0].parent if manifests else d / "app" / "src" / "main"
    res = main / "res"
    cache: dict = {}
    written: list = []
    for dens, px in DENSITIES:
        for base in ("ic_launcher", "ic_launcher_round"):
            written.append(str(_png(name, px, res / f"mipmap-{dens}" / f"{base}.png", cache)))
    _fix_adaptive_refs(res, name, cache, written)
    patched = [str(m) for m in manifests if _patch_application_tag(m)]
    if kind == "flutter-app":
        web = d / "web"
        if web.is_dir():
            written.append(str(_png(name, 192, web / "icons" / "Icon-192.png", cache)))
            written.append(str(_png(name, 512, web / "icons" / "Icon-512.png", cache)))
            written.append(str(_png(name, 32, web / "favicon.png", cache)))
        win = d / "windows" / "runner" / "resources"
        if win.is_dir():
            written.append(str(_ico(name, win / "app_icon.ico")))
    summary = f"android icons: {len(written)} files" + (f"; manifest patched: {len(patched)}" if patched else "")
    return Result(True, summary, artifacts=written, details={"manifest_patched": patched})


# ---------------------------------------------------------------- windows GUI

def _record_icon(d: Path, icon: str) -> None:
    p = d / ".appforge.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        data = {}
    data["icon"] = icon
    p.write_text(json.dumps(data, indent=1), encoding="utf-8")


def _patch_csproj(csproj: Path, icon_rel: str) -> bool:
    text = csproj.read_text(encoding="utf-8")
    line = f"<ApplicationIcon>{icon_rel}</ApplicationIcon>"
    if line in text:
        return False
    if "<ApplicationIcon>" in text:
        new = re.sub(r"<ApplicationIcon>.*?</ApplicationIcon>", line, text, count=1)
    elif "</PropertyGroup>" in text:
        new = text.replace("</PropertyGroup>", f"    {line}\n  </PropertyGroup>", 1)
    else:
        return False
    csproj.write_text(new, encoding="utf-8")
    return True


def _win_gui(d: Path, name: str) -> Result:
    ico = _ico(name, d / "app.ico")
    _record_icon(d, "app.ico")
    written = [str(ico)]
    patched = []
    for cs in d.rglob("*.csproj"):
        if _skipped(cs, d) or any("test" in part.lower() for part in cs.relative_to(d).parts):
            continue
        if _patch_csproj(cs, _rel(ico, cs.parent)):
            patched.append(str(cs))
    return Result(True, f"windows icon: app.ico (csproj patched: {len(patched)})", artifacts=written,
                  details={"csproj_patched": patched})


# ---------------------------------------------------------------- web

def _web(d: Path, name: str) -> Result:
    cache: dict = {}
    written = [str(_png(name, 192, d / "icon-192.png", cache)),
               str(_png(name, 512, d / "icon-512.png", cache))]
    fav = d / "favicon.ico"
    _ico(name, fav)
    written.append(str(fav))
    html = d / "index.html"
    if html.exists():
        text = html.read_text(encoding="utf-8")
        if not re.search(r"<link[^>]+rel=[\"'][^\"']*icon", text, re.I):
            m = re.search(r"<head[^>]*>", text, re.I)
            if m:
                text = text[:m.end()] + '\n  <link rel="icon" href="favicon.ico">' + text[m.end():]
                html.write_text(text, encoding="utf-8")
        manifest_href = re.search(r"<link[^>]+rel=[\"']manifest[\"'][^>]*href=[\"']([^\"']+)", text, re.I)
        candidates = [manifest_href.group(1)] if manifest_href else []
        candidates += ["manifest.webmanifest", "manifest.json"]
        for c in candidates:
            mp = d / c
            if mp.exists():
                try:
                    data = json.loads(mp.read_text(encoding="utf-8"))
                except ValueError:
                    break
                ours = [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
                        {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"}]
                others = [i for i in data.get("icons", []) if i.get("src") not in ("icon-192.png", "icon-512.png")]
                data["icons"] = ours + others
                mp.write_text(json.dumps(data, indent=2), encoding="utf-8")
                written.append(str(mp))
                break
    return Result(True, f"web icons: {len(written)} files", artifacts=written)


# ---------------------------------------------------------------- entry

def apply(d, kind, name) -> Result:
    try:
        d = Path(d)
        kind = (kind or "").strip()
        name = name or d.name
        if kind.startswith("android-") or kind == "flutter-app":
            return _android(d, name, kind)
        if kind in WIN_GUI_KINDS:
            return _win_gui(d, name)
        if kind in WEB_KINDS:
            return _web(d, name)
        return Result(True, f"no icon step for kind '{kind}'")
    except Exception as e:  # noqa: BLE001 - never raise into appforge
        return Result(False, f"icon step failed: {e!r}")
