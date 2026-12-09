"""Tests for assets.py (icon generation). Uses temp dirs only."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import assets  # noqa: E402
from PIL import Image  # noqa: E402


class IconTests(unittest.TestCase):
    def test_make_icon_is_rgba_square_with_transparent_corners(self):
        im = assets.make_icon("My Tasks", 128)
        self.assertEqual(im.mode, "RGBA")
        self.assertEqual(im.size, (128, 128))
        self.assertEqual(im.getpixel((0, 0))[3], 0)          # corner transparent
        self.assertGreater(im.getpixel((64, 30))[3], 200)    # body opaque

    def test_colours_depend_on_name(self):
        self.assertNotEqual(assets._colors("Alpha"), assets._colors("Beta"))
        self.assertEqual(assets._colors("Alpha"), assets._colors("Alpha"))

    def test_initials(self):
        self.assertEqual(assets._initials("My Tasks"), "MT")
        self.assertEqual(assets._initials("notes"), "N")
        self.assertEqual(assets._initials("MyTasksApp"), "MT")
        self.assertEqual(assets._initials(""), "A")


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="af_assets_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_unknown_and_cli_kinds_write_nothing(self):
        for kind in ("python-cli", "no-such-kind"):
            r = assets.apply(self.tmp, kind, "Calc")
            self.assertTrue(r.ok)
            self.assertEqual(list(self.tmp.iterdir()), [])

    def test_never_raises_on_missing_dir(self):
        r = assets.apply(self.tmp / "missing" / "deep", "web-app", "X")
        self.assertIsInstance(r.ok, bool)

    def test_android_mipmaps_and_manifest(self):
        main = self.tmp / "app" / "src" / "main"
        main.mkdir(parents=True)
        (main / "AndroidManifest.xml").write_text(
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '  <application android:label="@string/app_name" android:theme="@style/T">\n'
            '  </application>\n</manifest>\n', encoding="utf-8")
        r = assets.apply(self.tmp, "android-java", "Tasks")
        self.assertTrue(r.ok, r.summary)
        for dens, px in assets.DENSITIES:
            for base in ("ic_launcher", "ic_launcher_round"):
                p = main / "res" / f"mipmap-{dens}" / f"{base}.png"
                self.assertTrue(p.exists(), p)
                with Image.open(p) as im:
                    self.assertEqual(im.size, (px, px))
        xml = (main / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('android:icon="@mipmap/ic_launcher"', xml)
        self.assertIn('android:roundIcon="@mipmap/ic_launcher_round"', xml)
        self.assertIn('android:label="@string/app_name"', xml)
        self.assertIn('android:theme="@style/T"', xml)
        # second run must not duplicate attributes
        assets.apply(self.tmp, "android-java", "Tasks")
        xml2 = (main / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertEqual(xml2.count("android:icon="), 1)
        self.assertEqual(xml2.count("android:roundIcon="), 1)

    def test_android_adaptive_missing_foreground_is_created(self):
        res = self.tmp / "app" / "src" / "main" / "res"
        (res / "mipmap-anydpi-v26").mkdir(parents=True)
        (res / "mipmap-anydpi-v26" / "ic_launcher.xml").write_text(
            '<adaptive-icon><background android:drawable="@color/bg"/>'
            '<foreground android:drawable="@mipmap/ic_launcher_foreground"/></adaptive-icon>', encoding="utf-8")
        r = assets.apply(self.tmp, "android-compose", "Tasks")
        self.assertTrue(r.ok)
        fg = res / "mipmap-xxxhdpi" / "ic_launcher_foreground.png"
        self.assertTrue(fg.exists())
        with Image.open(fg) as im:
            self.assertEqual(im.size, (432, 432))

    def test_dotnet_winforms_icon_and_csproj(self):
        app = self.tmp / "src" / "Calc"
        test = self.tmp / "tests" / "Calc.Tests"
        app.mkdir(parents=True)
        test.mkdir(parents=True)
        proj = '<Project Sdk="Microsoft.NET.Sdk">\n  <PropertyGroup>\n    <OutputType>WinExe</OutputType>\n  </PropertyGroup>\n</Project>\n'
        (app / "Calc.csproj").write_text(proj, encoding="utf-8")
        (test / "Calc.Tests.csproj").write_text(proj, encoding="utf-8")
        r = assets.apply(self.tmp, "dotnet-winforms", "Calc")
        self.assertTrue(r.ok)
        ico = self.tmp / "app.ico"
        self.assertTrue(ico.exists())
        with Image.open(ico) as im:
            self.assertIn((256, 256), im.ico.sizes())
        self.assertIn("<ApplicationIcon>../../app.ico</ApplicationIcon>", (app / "Calc.csproj").read_text(encoding="utf-8"))
        self.assertNotIn("ApplicationIcon", (test / "Calc.Tests.csproj").read_text(encoding="utf-8"))


    def test_python_gui_writes_ico_and_records_json(self):
        (self.tmp / ".appforge.json").write_text(json.dumps({"kind": "python-gui", "name": "Notes"}), encoding="utf-8")
        r = assets.apply(self.tmp, "python-gui", "Notes")
        self.assertTrue(r.ok)
        self.assertTrue((self.tmp / "app.ico").exists())
        data = json.loads((self.tmp / ".appforge.json").read_text(encoding="utf-8"))
        self.assertEqual(data["icon"], "app.ico")
        self.assertEqual(data["kind"], "python-gui")

    def test_web_adds_link_and_manifest_icons(self):
        (self.tmp / "index.html").write_text("<!DOCTYPE html><html><head><title>T</title></head><body></body></html>",
                                             encoding="utf-8")
        (self.tmp / "manifest.webmanifest").write_text(json.dumps({"name": "T", "icons": []}), encoding="utf-8")
        r = assets.apply(self.tmp, "web-app", "Tasks")
        self.assertTrue(r.ok)
        self.assertTrue((self.tmp / "icon-192.png").exists())
        self.assertTrue((self.tmp / "icon-512.png").exists())
        self.assertTrue((self.tmp / "favicon.ico").exists())
        html = (self.tmp / "index.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<link rel="icon" href="favicon.ico">')
        man = json.loads((self.tmp / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual([i["src"] for i in man["icons"]], ["icon-192.png", "icon-512.png"])
        # idempotent link insert
        assets.apply(self.tmp, "web-app", "Tasks")
        self.assertEqual((self.tmp / "index.html").read_text(encoding="utf-8").count("favicon.ico"), 1)


if __name__ == "__main__":
    unittest.main()
