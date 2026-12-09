"""Tests for appforge smells.py. Run: python -m unittest tests.test_smells -v"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import smells  # noqa: E402
from common import Result  # noqa: E402


class SmellsTest(unittest.TestCase):
    def scan(self, files, kind="test"):
        tmp = Path(tempfile.mkdtemp(prefix="smells_"))
        self.addCleanup(shutil.rmtree, tmp, True)
        for rel, text in files.items():
            p = tmp / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
        return smells.check(tmp, kind)

    def assertFail(self, files, *needles):
        r = self.scan(files)
        self.assertFalse(r.ok, r.log)
        joined = "\n".join(r.details["fails"])
        for n in needles:
            self.assertIn(n, joined)
        return r

    # ---- FAIL rules
    def test_python_stub_pass(self):
        self.assertFail({"app/logic.py": "def total(items):\n    pass\n"}, "logic.py:1", "stub")

    def test_python_ellipsis_and_raise_stub(self):
        self.assertFail({"app/a.py": "def f():\n    ...\n\ndef g():\n    raise NotImplementedError\n"},
                        "a.py:1", "a.py:4")

    def test_abstract_and_protocol_not_flagged(self):
        r = self.scan({"app/base.py": "from abc import ABC, abstractmethod\nclass Shape(ABC):\n"
                                      "    @abstractmethod\n    def area(self):\n        pass\n"})
        self.assertTrue(r.ok, r.log)
        self.assertEqual(r.details["fails"], [])

    def test_placeholder_phrase(self):
        self.assertFail({"app/ui.py": 'label = "Hello World"\n'}, "ui.py:1", "Hello World")

    def test_kotlin_todo_call(self):
        self.assertFail({"app/src/main/java/com/appforge/x/Screen.kt": "fun Screen() {\n    TODO(\"list\")\n}\n"},
                        "Screen.kt:2", "TODO()")

    def test_todo_comment(self):
        self.assertFail({"app/main.py": "x = 1\n# TODO wire the button\n"}, "main.py:2", "TODO/FIXME")

    def test_activity_without_ui(self):
        self.assertFail({"app/src/main/java/com/appforge/x/MainActivity.kt":
                         "class MainActivity : ComponentActivity() {\n"
                         "    override fun onCreate(b: Bundle?) {\n        super.onCreate(b)\n    }\n}\n"},
                        "MainActivity.kt:1", "Activity never sets a UI")

    def test_empty_setcontent(self):
        self.assertFail({"app/A.kt": "class A : ComponentActivity() {\n  override fun onCreate() {\n"
                                     "    setContent {\n    }\n  }\n}\n"}, "A.kt:3", "empty setContent")

    def test_empty_layout_xml(self):
        self.assertFail({"app/res/layout/activity_main.xml":
                         '<?xml version="1.0"?>\n<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"\n'
                         '    android:layout_width="match_parent" />\n'},
                        "activity_main.xml:1", "empty layout")

    def test_empty_html_body(self):
        self.assertFail({"app/index.html": "<html><head><title>x</title></head>\n<body>\n</body></html>\n"},
                        "index.html:2", "<body>")

    def test_tkinter_mainloop_no_widgets(self):
        self.assertFail({"app/gui.py": "import tkinter as tk\nroot = tk.Tk()\nroot.title('x')\nroot.mainloop()\n"},
                        "gui.py:4", "tkinter")

    def test_winforms_no_controls(self):
        self.assertFail({"app/Form1.cs": "using System.Windows.Forms;\npublic partial class Form1 : Form\n{\n"
                                         "    public Form1() { InitializeComponent(); }\n}\n"},
                        "Form1.cs:2", "WinForms")

    def test_js_exported_empty(self):
        self.assertFail({"app/src/api.js": "export function load() {}\nexport const save = (x) => {}\n"},
                        "api.js:1", "api.js:2")

    def test_rust_todo(self):
        self.assertFail({"app/src/lib.rs": "pub fn go() -> u32 {\n    todo!()\n}\n"}, "lib.rs:2", "todo!")

    def test_go_panic_not_implemented(self):
        self.assertFail({"app/main.go": 'package main\n\nfunc Run() {\n\tpanic("not implemented")\n}\n'},
                        "main.go:4", "panic")

    def test_csharp_not_implemented_exception(self):
        self.assertFail({"app/Service.cs": "public class Service {\n    public void Run() "
                                           "{ throw new NotImplementedException(); }\n}\n"},
                        "Service.cs:2", "NotImplemented")

    def test_no_source_fails(self):
        r = self.scan({})
        self.assertFalse(r.ok)

    # ---- no false positives
    def test_clean_mini_app_passes(self):
        files = {
            "app/main.py": "def total(items):\n    return sum(items)\n\n"
                           "placeholder = 'x'\n\nif __name__ == '__main__':\n    print(total([1, 2]))\n",
            "app/src/main/java/com/appforge/todo/MainActivity.kt":
                "class MainActivity : ComponentActivity() {\n"
                "    override fun onCreate(b: Bundle?) {\n        super.onCreate(b)\n"
                "        setContent { TodoScreen() }\n    }\n}\n"
                "@Composable fun TodoScreen() {\n    val placeholder = \"Add todo\"\n"
                "    Text(\"My todo list\")\n}\n",
            "app/web/index.html": "<html><body><h1>My Tasks</h1><script>var x=1;</script></body></html>\n",
            "app/tests/test_main.py": "def test_total():\n    assert True\n",
            "README.md": "Hello World. TODO: docs. coming soon\n",
            "DEMANDS.md": "- [ ] Shows Hello World\n",
        }
        r = self.scan(files)
        self.assertTrue(r.ok, r.log)
        self.assertEqual(r.details["fails"], [])

    def test_docs_and_licence_skipped(self):
        r = self.scan({"README.md": "Hello World TODO\n", "LICENSE": "Lorem ipsum",
                       "app/logic.py": "def f():\n    return 1\n"})
        self.assertTrue(r.ok, r.log)

    def test_no_tests_is_warning_only(self):
        r = self.scan({"app/logic.py": "def f():\n    return 1\n"})
        self.assertTrue(r.ok, r.log)
        self.assertTrue(any("no test files" in w for w in r.details["warns"]))

    # ---- Flutter / Dart
    def test_flutter_activity_extends_flutteractivity_ok(self):
        r = self.scan({"pubspec.yaml": "name: app\n",
                       "android/app/src/main/kotlin/com/x/MainActivity.kt":
                       "package com.x\nimport io.flutter.embedding.android.FlutterActivity\n"
                       "class MainActivity : FlutterActivity()\n",
                       "lib/main.dart": "void main() {}\n"}, kind="flutter-app")
        self.assertTrue(r.ok, r.log)
        self.assertEqual(r.details["fails"], [])

    def test_flutter_generated_runner_skipped(self):
        files = {"android/app/src/main/java/com/x/MainActivity.kt":
                 "class MainActivity : Activity() {\n    fun a() {}\n}\n",
                 "lib/main.dart": "void main() {}\n"}
        self.assertTrue(self.scan(dict(files, **{"pubspec.yaml": "name: app\n"}), kind="flutter-app").ok)
        self.assertFalse(self.scan(dict(files)).ok)  # not flutter: Activity scanned

    def test_dart_empty_build_fails(self):
        self.assertFail({"pubspec.yaml": "name: app\n",
                         "lib/home.dart": "class Home extends StatelessWidget {\n"
                                          "  @override\n  Widget build(BuildContext context) {\n"
                                          "    return Container();\n  }\n}\n"},
                        "home.dart:3", "empty Container")

    def test_dart_unimplemented_and_todo_fail(self):
        self.assertFail({"pubspec.yaml": "name: app\n",
                         "lib/a.dart": "void load() {\n  throw UnimplementedError();\n}\n"
                                       "// TODO wire api\n"},
                        "a.dart:2", "UnimplementedError", "a.dart:4", "TODO/FIXME")

    def test_dart_placeholder_fails(self):
        self.assertFail({"pubspec.yaml": "name: app\n",
                         "lib/b.dart": "Text('Hello World')\n"}, "b.dart:1", "Hello World")

    def test_dart_real_app_passes(self):
        r = self.scan({"pubspec.yaml": "name: app\n",
                       "lib/main.dart": "void main() => runApp(const TodoApp());\n",
                       "lib/home.dart": "class Home extends StatelessWidget {\n  @override\n"
                                        "  Widget build(BuildContext context) {\n"
                                        "    return Scaffold(body: ListView(children: [Text('My Tasks')]));\n"
                                        "  }\n}\n",
                       "test/home_test.dart": "void main() {}\n"}, kind="flutter-app")
        self.assertTrue(r.ok, r.log)
        self.assertEqual(r.details["fails"], [])

    def test_check_never_raises(self):
        r = smells.check(Path("Z:/no_such_folder_zz"), "x")
        self.assertIsInstance(r, Result)


if __name__ == "__main__":
    unittest.main()
