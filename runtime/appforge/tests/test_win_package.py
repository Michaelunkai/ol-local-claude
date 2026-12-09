"""Offline tests for win_package: staging + Inno Setup script generation (no ISCC needed)."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import win_package as wp  # noqa: E402


class WinPackageIssTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wp-test-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _proj(self, sub):
        d = self.tmp / sub
        d.mkdir(parents=True)
        return d

    def _iss(self, d, kind, name="My Test App"):
        stage = d / "release" / "_stage" / "my-test-app"
        spec, err = wp._prepare(d, kind, name, stage)
        self.assertIsNotNone(spec, err)
        return spec, wp._iss_text(spec)

    def test_web_app_uses_edge_app_mode(self):
        d = self._proj("web")
        (d / "index.html").write_text("<h1>Hi</h1>", encoding="utf-8")
        (d / "app.js").write_text("x", encoding="utf-8")
        spec, iss = self._iss(d, "web-app")
        self.assertEqual(spec["mode"], "html")
        self.assertIn("--app={code:AppUrl|x}", iss)
        self.assertIn("function EdgeExe", iss)
        self.assertNotIn("ChangesEnvironment=yes", iss)
        self.assertTrue((spec["stage"] / "app.js").exists())

    def test_python_gui_launches_with_pythonw_and_skips_tests(self):
        d = self._proj("gui")
        (d / "app.pyw").write_text("print(1)", encoding="utf-8")
        (d / "tests").mkdir()
        (d / "tests" / "test_x.py").write_text("", encoding="utf-8")
        spec, iss = self._iss(d, "python-gui")
        self.assertEqual(spec["entry"], "app.pyw")
        self.assertIn("function PyW", iss)
        self.assertIn('Parameters: """{app}\\app.pyw"""', iss)
        self.assertFalse((spec["stage"] / "tests").exists())

    def test_dotnet_winforms_ships_publish_dir(self):
        d = self._proj("wf")
        pub = d / "publish"
        pub.mkdir()
        (pub / "Forge.exe").write_bytes(b"MZ")
        (pub / "Forge.runtimeconfig.json").write_text("{}", encoding="utf-8")
        spec, iss = self._iss(d, "dotnet-winforms")
        self.assertEqual(spec["entry"], "Forge.exe")
        self.assertTrue((spec["stage"] / "Forge.runtimeconfig.json").exists())
        self.assertIn("Filename: \"{app}\\Forge.exe\"", iss)
        self.assertIn("PrivilegesRequired=lowest", iss)
        self.assertIn("Publisher", iss)

    def test_rust_cli_adds_user_path_and_uninstall_cleanup(self):
        d = self._proj("rs")
        (d / "Cargo.toml").write_text('[package]\nname = "forge-rs"\nversion = "0.1.0"\n', encoding="utf-8")
        rel = d / "target" / "release"
        rel.mkdir(parents=True)
        (rel / "forge-rs.exe").write_bytes(b"MZ")
        spec, iss = self._iss(d, "rust-cli")
        self.assertTrue(spec["path_add"])
        self.assertIn("ChangesEnvironment=yes", iss)
        self.assertIn("usPostUninstall", iss)
        self.assertIn("RegWriteExpandStringValue(HKCU, 'Environment', 'Path'", iss)

    def test_icon_only_when_ico_declared(self):
        d = self._proj("ic")
        (d / "index.html").write_text("<h1>Hi</h1>", encoding="utf-8")
        (d / "icon.ico").write_bytes(b"\x00\x00")
        (d / ".appforge.json").write_text(json.dumps({"icon": "icon.ico", "version": "2.3.4"}), encoding="utf-8")
        spec, iss = self._iss(d, "web-app")
        self.assertIn("app.ico", iss)
        self.assertIn("AppVersion={#MyAppVersion}", iss)
        self.assertIn('"2.3.4"', iss)
        self.assertTrue((spec["stage"] / "app.ico").exists())

    def test_unsupported_kind_refused(self):
        d = self._proj("x")
        res = wp.package(d, "android-compose", "X")
        self.assertFalse(res.ok)
        self.assertIn("not supported", res.summary)


if __name__ == "__main__":
    unittest.main()
