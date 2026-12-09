"""Tests for win_install.py. Run: cd F:/backup/AI/aireb-tools/appforge && python -m unittest tests.test_win_install -v"""
import os
import shutil
import sys
import tempfile
import unittest
import winreg
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import win_install as wi  # noqa: E402

PROBE = '''import tkinter as tk
root = tk.Tk()
root.title("AF Probe")
tk.Label(root, text="Probe Label").pack(padx=20, pady=10)
tk.Button(root, text="Probe Button").pack(padx=20, pady=10)
root.after(20000, root.destroy)
root.mainloop()
'''
APP = "AF Probe Test"
CLI = "AF Probe Cli Test"


def _reg_exists(slug):
    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{wi.UNINST_ROOT}\\AppForge-{slug}"))
        return True
    except OSError:
        return False


class WinInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="af_wi_"))
        (self.tmp / "probe.pyw").write_text(PROBE, encoding="utf-8")
        self.shots = self.tmp / "shots"
        wi.uninstall_app(APP)  # clean leftovers from earlier runs

    def tearDown(self):
        wi.uninstall_app(APP)
        wi.uninstall_cli(CLI)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_smoke_gui_probe(self):
        r = wi.smoke_gui(str(self.tmp / "probe.pyw"), title_re="AF Probe", wait=15, shot_dir=str(self.shots))
        print("\n", r.summary, r.details.get("texts"))
        self.assertTrue(r.ok, r.summary)
        # KNOWN GAP: tkinter Label/Button text is not exposed to UIA (only window chrome is),
        # so only the window title is asserted here.
        self.assertIn("AF Probe", r.details["texts"])
        self.assertTrue(Path(r.details["screenshot"]).exists())

    def test_install_and_uninstall_app(self):
        r = wi.install_app(APP, str(self.tmp), "probe.pyw", "python-gui")
        print("\n", r.summary)
        self.assertTrue(r.ok, r.summary)
        slug = wi._slug(APP)
        lnk = wi.START_DIR / (wi._safe_file(APP) + ".lnk")
        desk = wi._desktop_dir() / (wi._safe_file(APP) + ".lnk")
        self.assertTrue(lnk.exists())
        self.assertTrue(desk.exists())
        self.assertTrue(_reg_exists(slug))
        self.assertTrue((wi.PROGRAMS / slug / "probe.pyw").exists())
        # reinstall keeps previous copy as .bak
        r2 = wi.install_app(APP, str(self.tmp), "probe.pyw", "python-gui")
        self.assertTrue(r2.ok, r2.summary)
        self.assertTrue((wi.PROGRAMS / (slug + ".bak")).exists())
        u = wi.uninstall_app(APP)
        self.assertTrue(u.ok, u.summary)
        self.assertFalse(lnk.exists())
        self.assertFalse(desk.exists())
        self.assertFalse(_reg_exists(slug))
        self.assertFalse((wi.PROGRAMS / slug).exists())
        self.assertFalse((wi.PROGRAMS / (slug + ".bak")).exists())

    def test_install_missing_entry_refused(self):
        r = wi.install_app(APP, str(self.tmp), "nope.pyw", "python-gui")
        self.assertFalse(r.ok)
        self.assertFalse((wi.PROGRAMS / wi._slug(APP)).exists())

    def test_cli_shim_install_refuse_uninstall(self):
        target = self.tmp / "dummy.cmd"
        target.write_text("@echo dummy\r\n", encoding="utf-8")
        shim = wi.BIN_DIR / (wi._slug(CLI) + ".cmd")
        wi.uninstall_cli(CLI)  # only removes our own shim; leftover foreign file is caught below
        self.assertFalse(shim.exists(), "shim name collides with an existing file")
        r = wi.install_cli(CLI, str(target), "--flag")
        self.assertTrue(r.ok, r.summary)
        body = shim.read_text(encoding="utf-8")
        self.assertIn("rem appforge-shim", body)
        self.assertIn(f'"{target}" --flag %*', body)
        # overwrite refusal: a foreign file with same name
        shim.write_bytes(b"@echo not ours\r\n")
        r2 = wi.install_cli(CLI, str(target))
        self.assertFalse(r2.ok)
        self.assertEqual(shim.read_bytes(), b"@echo not ours\r\n")
        shim.unlink()  # test-owned foreign file; remove it so the shim-removal path runs clean
        r3 = wi.install_cli(CLI, str(target))
        self.assertTrue(r3.ok, r3.summary)
        self.assertTrue(wi.uninstall_cli(CLI).ok)
        self.assertFalse(shim.exists())


if __name__ == "__main__":
    unittest.main()
