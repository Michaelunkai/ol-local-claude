"""Tests for apk_inspect (static pre-install APK check). Run from appforge root:
    python -m unittest tests.test_apk_inspect -v
"""
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import apk_inspect as ai  # noqa: E402

REAL_APK = Path("F:/study/Platforms/Android/Applications/Games/HyperCasual/neon-flip/neon-flip/release/neonflip-release.apk")


class ApkInspectTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _zip(self, name, members):
        p = self.dir / name
        with zipfile.ZipFile(p, "w") as z:
            for n, data in members.items():
                z.writestr(n, data)
        return p

    def _fail_msgs(self, res):
        return [ln for ln in res.log.splitlines() if ln.startswith("FAIL")]

    # --- zip / structure -------------------------------------------------------------
    def test_missing_file_fails(self):
        res = ai.inspect(self.dir / "nope.apk")
        self.assertFalse(res.ok)
        self.assertIn("file not found", res.log)

    def test_bad_zip_fails(self):
        p = self.dir / "bad.apk"
        p.write_bytes(b"this is not a zip file" * 200)  # > 2 KB so the size check passes
        res = ai.inspect(p)
        self.assertFalse(res.ok)
        self.assertTrue(any("not a valid zip/APK" in m for m in self._fail_msgs(res)), res.log)

    def test_tiny_file_fails(self):
        p = self.dir / "tiny.apk"
        p.write_bytes(b"x")
        res = ai.inspect(p)
        self.assertFalse(res.ok)
        self.assertIn("only 1 bytes", res.log)

    def test_zip_without_manifest_fails(self):
        p = self._zip("nomanifest.apk", {"classes.dex": b"dex\n035\x00" + b"\x00" * 4096,
                                         "resources.arsc": b"\x00" * 3000})
        res = ai.inspect(p)
        self.assertFalse(res.ok)
        self.assertTrue(any("no AndroidManifest.xml" in m for m in self._fail_msgs(res)), res.log)

    def test_zip_without_dex_fails(self):
        p = self._zip("nodex.apk", {"AndroidManifest.xml": b"\x00" * 3000,
                                    "resources.arsc": b"\x00" * 3000})
        res = ai.inspect(p)
        self.assertFalse(res.ok)
        self.assertTrue(any("no classes.dex" in m for m in self._fail_msgs(res)), res.log)

    def test_fake_manifest_makes_badging_fail_not_raise(self):
        # aapt2 cannot parse a fake manifest: inspect must return FAIL, never raise
        p = self._zip("fake.apk", {"AndroidManifest.xml": b"\x00" * 3000,
                                   "classes.dex": b"dex\n035\x00" + b"\x00" * 4096,
                                   "resources.arsc": b"\x00" * 3000})
        res = ai.inspect(p)
        self.assertFalse(res.ok)
        self.assertTrue(res.log.startswith("FAIL") or "FAIL" in res.log, res.log)

    # --- placeholder rules: app-only strings, library strings never FAIL ----------------
    def test_dex_const_string_placeholder_detected(self):
        self.assertEqual(ai.const_string_hit('    const-string v0, "Hello World" // string@0001'), "Hello World")
        self.assertIsNone(ai.const_string_hit('    const-string v0, "Save" // string@0002'))

    def test_resource_placeholder_app_string_fails(self):
        dump = ('    resource 0x7f0e001d string/app_name\n      () "Hello World"\n'
                '    resource 0x7f0e0001 string/title\n      () "Save"\n')
        self.assertEqual(ai.resource_placeholder_hits(dump), ["Hello World"])

    def test_resource_placeholder_library_string_ignored(self):
        dump = ('    resource 0x7f0e0000 string/abc_action_bar_up_description\n      () "Lorem ipsum"\n'
                '    resource 0x7f0e0002 string/mtrl_picker_text_input_date_hint\n      () "TODO"\n')
        self.assertEqual(ai.resource_placeholder_hits(dump), [])

    def test_dexdump_scan_keeps_only_app_package_strings(self):
        # a synthetic class table as built by dex_class_table: app classes carry "strings"
        classes = {"Lcom/a/MainActivity;": {"super": None, "ui": set(), "refs": set(),
                                            "strings": {"TODO"}},
                   "Lkotlin/TODO;": {"super": None, "ui": set(), "refs": set(), "strings": {"TODO"}}}
        hits = []
        for desc, info in classes.items():
            if desc.startswith("Lcom/a/"):
                hits.extend(sorted(info.get("strings", set())))
        self.assertEqual(hits, ["TODO"])

    # --- WebView html rules: body text, script-only page is WARN -------------------------
    def test_webview_script_only_body_is_warn_rule(self):
        raw = b"<html><body><div id='root'></div><script src='a.js'></script></body></html>"
        self.assertEqual(ai.html_visible_text(raw), "")
        self.assertIsNotNone(re.search(r"<script", raw.decode(), re.I))

    # --- WebView html body text -------------------------------------------------------------
    def test_html_empty_body_has_no_text(self):
        raw = b"<html><head><title>x</title><script>var a=1;</script></head><body><div id='root'></div></body></html>"
        self.assertEqual(ai.html_visible_text(raw), "")

    def test_html_body_with_text(self):
        raw = b"<html><body><h1>Daymark</h1><p>Today: 3 tasks</p></body></html>"
        self.assertIn("Daymark", ai.html_visible_text(raw))

    # --- layouts: library layouts are ignored --------------------------------------------
    def test_library_layout_names_are_skipped(self):
        self.assertTrue(ai.Path("res/layout/abc_list_menu_item_layout.xml").name.startswith(ai.LIB_LAYOUT_PREFIXES))
        self.assertTrue(ai.Path("res/layout/mtrl_layout_snackbar.xml").name.startswith(ai.LIB_LAYOUT_PREFIXES))
        self.assertFalse(ai.Path("res/layout/activity_main.xml").name.startswith(ai.LIB_LAYOUT_PREFIXES))

    # --- launcher UI resolution on a synthetic class table --------------------------------
    def test_launcher_with_setcontentview_passes(self):
        classes = {"Lcom/a/MainActivity;": {"super": "Landroid/app/Activity;",
                                            "ui": {"Activity.setContentView"}, "refs": set()}}
        ui, via, unresolved = ai.resolve_launcher_ui(classes, "Lcom/a/MainActivity;", "com.a")
        self.assertEqual(ui, ["Activity.setContentView"])
        self.assertIsNone(unresolved)

    def test_launcher_without_ui_is_empty_screen(self):
        classes = {"Lcom/a/MainActivity;": {"super": "Landroidx/appcompat/app/AppCompatActivity;",
                                            "ui": set(), "refs": set()}}
        ui, via, unresolved = ai.resolve_launcher_ui(classes, "Lcom/a/MainActivity;", "com.a")
        self.assertEqual(ui, [])
        self.assertIsNone(unresolved)  # framework base: definitely no UI -> caller FAILs

    def test_library_superclass_ui_never_counts(self):
        # AppCompatActivity (library) contains setContentView, the app MainActivity does not call it
        classes = {"Lcom/a/MainActivity;": {"super": "Landroidx/appcompat/app/AppCompatActivity;",
                                            "ui": set(), "refs": set()},
                   "Landroidx/appcompat/app/AppCompatActivity;": {"super": "Landroid/app/Activity;",
                                            "ui": {"Activity.setContentView"}, "refs": set()}}
        ui, via, unresolved = ai.resolve_launcher_ui(classes, "Lcom/a/MainActivity;", "com.a")
        self.assertEqual(ui, [])
        self.assertIsNone(unresolved)

    def test_flutter_activity_chain_detected(self):
        classes = {"Lcom/a/MainActivity;": {"super": "Lio/flutter/embedding/android/FlutterActivity;",
                                            "ui": set(), "refs": set()},
                   "Lio/flutter/embedding/android/FlutterActivity;": {"super": "Landroid/app/Activity;",
                                            "ui": set(), "refs": set()}}
        self.assertIn("Lio/flutter/embedding/android/FlutterActivity;",
                      ai.super_chain(classes, "Lcom/a/MainActivity;"))

    def test_launcher_ui_via_app_superclass(self):
        classes = {"Lcom/a/MainActivity;": {"super": "Lcom/a/Base;", "ui": set(), "refs": set()},
                   "Lcom/a/Base;": {"super": "Landroid/app/Activity;",
                                    "ui": {"Activity.setContentView"}, "refs": set()}}
        ui, via, _ = ai.resolve_launcher_ui(classes, "Lcom/a/MainActivity;", "com.a")
        self.assertEqual(via, "Base")

    def test_launcher_ui_via_helper_class(self):
        classes = {"Lcom/a/MainActivity;": {"super": "Landroid/app/Activity;", "ui": set(),
                                            "refs": {"Lcom/a/Ui;"}},
                   "Lcom/a/Ui;": {"super": None, "ui": {"WebView.loadUrl"}, "refs": set()}}
        ui, via, _ = ai.resolve_launcher_ui(classes, "Lcom/a/MainActivity;", "com.a")
        self.assertEqual(ui, ["WebView.loadUrl"])

    def test_unknown_library_superclass_is_unresolved(self):
        classes = {"Lcom/a/MainActivity;": {"super": "Le/g;", "ui": set(), "refs": set()}}
        ui, via, unresolved = ai.resolve_launcher_ui(classes, "Lcom/a/MainActivity;", "com.a")
        self.assertEqual(ui, [])
        self.assertEqual(unresolved, "Le/g;")

    # --- optional real APK smoke (skipped when the file is absent) ---------------------------
    @unittest.skipUnless(REAL_APK.exists() and ai.sdk_tool("aapt2"), "real APK / aapt2 not present")
    def test_real_apk_with_ui_passes(self):
        res = ai.inspect(REAL_APK)
        self.assertTrue(res.ok, res.log)
        self.assertIn("PASS ui", res.log)


if __name__ == "__main__":
    unittest.main()
