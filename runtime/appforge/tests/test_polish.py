"""Tests for appforge polish.py. Run: python -m unittest tests.test_polish -v"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import polish  # noqa: E402

GOOD_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Notes</title><link rel="icon" href="favicon.svg">
<link rel="stylesheet" href="styles.css"></head>
<body><label for="q">Search</label><input id="q" type="text">
<img src="a.png" alt="logo"><ul><li>x</li></ul><p>No items yet</p>
<button aria-label="Close">X</button></body></html>
"""
GOOD_CSS = """body { display: flex; }
:focus-visible { outline: 2px solid; }
@media (max-width: 600px) { body { display: block; } }
@media (prefers-color-scheme: dark) { body { color: #eee; } }
"""
BAD_HTML = """<html><body><input type="text"><img src="a.png">
<button></button><ul><li>x</li></ul></body></html>
"""
BAD_CSS = "button { outline: none; }\n"

GOOD_MANIFEST = """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
<application android:label="@string/app_name" android:icon="@mipmap/ic_launcher"
 android:supportsRtl="true"></application></manifest>
"""
BAD_MANIFEST = """<manifest xmlns:android="http://schemas.android.com/apk/res/android">
<application android:label="com.appforge.foo" ></application></manifest>
"""
GOOD_KT = """package com.x
@Composable fun Screen(items: List<String>) {
  MaterialTheme { Column(Modifier.padding(16.dp)) {
    if (items.isEmpty()) Text(stringResource(R.string.empty))
    Icon(Icons.Default.Add, contentDescription = "Add")
    LazyColumn { items(items) { Text(it) } }
    TextField(value = "", onValueChange = {}, isError = false)
  } }
}
"""
BAD_KT = """package com.x
@Composable fun Screen(items: List<String>) {
  setContent { Column {
    Text("Hello there friend")
    Icon(Icons.Default.Add)
    Modifier.size(24.dp).clickable { }
    LazyColumn { items(items) { Text(it) } }
    TextField(value = "", onValueChange = {})
  } }
}
"""
BAD_MANIFEST_OK = BAD_MANIFEST

GOOD_CLI = '''import argparse, sys
def main():
    """Examples: tool --version"""
    p = argparse.ArgumentParser(prog="tool", epilog="Examples: tool hello")
    p.add_argument("--version", action="version", version="1.0")
    p.parse_args()
    sys.exit(0)
'''
BAD_CLI = '''def main(argv):
    print("Error: failed to read file")
    return
'''

GOOD_DESK = '''import tkinter as tk
from tkinter import messagebox
root = tk.Tk()
root.title("Task Manager")
root.minsize(480, 360)
root.iconphoto(True, tk.PhotoImage(file="i.png"))
b = tk.Button(root, text="Save", padx=8, pady=4)
root.bind("<Return>", lambda e: messagebox.showinfo("Saved", "ok"))
def delete_item():
    if messagebox.askyesno("Confirm", "Are you sure?"): pass
root.mainloop()
'''
BAD_DESK = '''import tkinter as tk
root = tk.Tk()
b = tk.Button(root, text="Go")
def delete_item(): pass
root.mainloop()
'''

GOOD_README = "# App\n\n## Usage\n\n    python -m app\n"


def _tree(files):
    tmp = Path(tempfile.mkdtemp(prefix="polish_"))
    for rel, text in files.items():
        p = tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return tmp


class PolishTest(unittest.TestCase):
    def check(self, files, kind="unknown"):
        d = _tree(files)
        self.addCleanup(shutil.rmtree, d, True)
        return polish.check(d, kind)

    def areas(self, r):
        return {line.split("]")[0].split("[")[1] for line in r.log.splitlines() if line.startswith("ADVICE")}

    def score(self, r):
        return r.details["score"]

    def assertAlwaysOk(self, r):
        self.assertTrue(r.ok)
        self.assertIn("advice items", r.summary)

    def test_never_fails_on_missing_dir(self):
        r = polish.check(Path(tempfile.gettempdir()) / "appforge_no_such_dir_xyz", "web")
        self.assertTrue(r.ok)

    def test_never_fails_on_empty_dir(self):
        d = _tree({"x.txt": ""})
        self.addCleanup(shutil.rmtree, d, True)
        r = polish.check(d, "android")
        self.assertAlwaysOk(r)

    def test_web_poor_sample_gives_advice(self):
        r = self.check({"index.html": BAD_HTML, "styles.css": BAD_CSS}, "web")
        self.assertAlwaysOk(r)
        self.assertTrue({"responsive", "a11y", "title", "icon"} <= self.areas(r), r.log)
        self.assertLess(self.score(r), 70)

    def test_web_good_sample_scores_high(self):
        r = self.check({"index.html": GOOD_HTML, "styles.css": GOOD_CSS}, "web")
        self.assertAlwaysOk(r)
        self.assertGreaterEqual(self.score(r), 90, r.log)

    def test_android_poor_sample_flags_icon_label_strings_and_validation(self):
        r = self.check({"app/src/main/AndroidManifest.xml": BAD_MANIFEST,
                        "app/src/main/java/MainActivity.kt": BAD_KT}, "android")
        self.assertAlwaysOk(r)
        for needle in ("icon", "name", "strings", "a11y", "touch", "validation", "empty", "theme"):
            self.assertIn(needle, self.areas(r), r.log)
        self.assertIn("ADVICE [strings]", r.log)

    def test_android_good_sample_has_no_string_or_a11y_advice(self):
        r = self.check({"app/src/main/AndroidManifest.xml": GOOD_MANIFEST,
                        "app/src/main/java/MainActivity.kt": GOOD_KT,
                        "app/src/main/res/values/strings.xml":
                            '<resources><string name="app_name">Notes</string></resources>',
                        "app/src/main/res/mipmap-anydpi-v26/ic_launcher.xml": "<adaptive-icon/>"}, "android")
        self.assertAlwaysOk(r)
        self.assertNotIn("strings", self.areas(r), r.log)
        self.assertNotIn("a11y", self.areas(r), r.log)
        self.assertNotIn("icon", self.areas(r), r.log)

    def test_cli_poor_sample_gives_advice(self):
        r = self.check({"tool.py": BAD_CLI}, "python-cli")
        self.assertAlwaysOk(r)
        for needle in ("cli", ):
            self.assertIn(needle, self.areas(r), r.log)
        self.assertIn("--version", r.log)
        self.assertIn("stdout", r.log)

    def test_cli_good_sample_has_no_cli_advice(self):
        r = self.check({"tool.py": GOOD_CLI}, "python-cli")
        self.assertAlwaysOk(r)
        self.assertNotIn("cli", self.areas(r), r.log)

    def test_desktop_poor_sample_gives_advice(self):
        r = self.check({"main.py": BAD_DESK}, "python-gui")
        self.assertAlwaysOk(r)
        for needle in ("window", "keyboard", "layout", "feedback", "confirm"):
            self.assertIn(needle, self.areas(r), r.log)

    def test_desktop_good_sample_has_no_window_or_confirm_advice(self):
        r = self.check({"main.py": GOOD_DESK}, "python-gui")
        self.assertAlwaysOk(r)
        self.assertNotIn("window", self.areas(r), r.log)
        self.assertNotIn("confirm", self.areas(r), r.log)

    def test_general_readme_tests_and_secret(self):
        files = {"README.md": "# App\n", "main.py": 'API_KEY = "abcdefghijklmnopqrstu123"\n',
                 "DEMANDS.md": "- [ ] a\n- [ ] b\n- [ ] c\n",
                 "tests/test_a.py": "def test_one():\n    pass\n"}
        r = self.check(files, "unknown")
        self.assertAlwaysOk(r)
        self.assertIn("docs", self.areas(r))
        self.assertIn("tests", self.areas(r))
        self.assertIn("security", self.areas(r))
        self.assertNotIn("abcdefghijklmnopqrstu123", r.log)  # never echo the secret

    def test_general_good_readme_gitignore_and_enough_tests(self):
        files = {"README.md": GOOD_README, ".gitignore": "build/\n", "main.py": "print('x')\n",
                 "DEMANDS.md": "- [ ] a\n",
                 "tests/test_a.py": "def test_one():\n    pass\n"}
        r = self.check(files, "unknown")
        self.assertAlwaysOk(r)
        self.assertNotIn("docs", self.areas(r), r.log)
        self.assertNotIn("tests", self.areas(r), r.log)
        self.assertNotIn("repo", self.areas(r), r.log)

    def test_skips_build_dirs(self):
        r = self.check({"build/index.html": BAD_HTML, "README.md": GOOD_README}, "web")
        self.assertNotIn("index.html", r.log)

    def test_summary_format(self):
        r = self.check({"x.py": "print(1)\n"}, "unknown")
        self.assertRegex(r.summary, r"^\d+ advice items \(score \d+/100\)$")
        self.assertTrue(r.log.startswith("ADVICE") or r.log.startswith("no advice"))


if __name__ == "__main__":
    unittest.main()
