"""Tests for planner.plan: kind choice, name, DEMANDS.md draft. Run: python -m unittest tests.test_planner -v"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "kinds"))

import demands  # noqa: E402
import planner  # noqa: E402

KINDS = ["android-compose", "android-java", "android-webview", "cpp-cmake", "dotnet-console",
         "dotnet-winforms", "dotnet-wpf", "electron-app", "flutter-app", "go-cli", "java-cli", "java-gui",
         "node-cli", "node-server", "ps-module", "python-cli", "python-game", "python-gui", "python-qt",
         "python-web", "rust-cli", "web-app", "web-game", "web-react"]

TIP = ("Create and install on my Android phone an app called Tip Split that calculates the tip "
       "(10/15/20%) for a bill and splits it between N people")


def P(text, d=None, kinds=KINDS):
    return planner.plan(text, d, kinds)


def lines(r):
    return r.details["demands"]


def has(r, s):
    return any(s in x for x in lines(r))


class PlannerTests(unittest.TestCase):
    def test_tip_split_android_webview_install(self):
        r = P(TIP)
        self.assertTrue(r.ok)
        self.assertEqual(r.details["kind"], "android-webview")
        self.assertEqual(r.details["name"], "Tip Split")
        self.assertTrue(has(r, 'ui: "Tip Split"'))
        self.assertTrue(has(r, "Installed on the device"))
        self.assertTrue(has(r, 'Calculates the tip (10/15/20%) for a bill | flow: tap "<input field>"; '
                               'type "100"; tap "<button>"; expect "15.00"'))
        self.assertTrue(has(r, "Splits it between N people"))
        self.assertEqual(len(lines(r)), 4)

    def test_native_material_is_compose(self):
        r = P('Build a native Android app called Notes Pro with a note list screen titled "Notes"')
        self.assertEqual(r.details["kind"], "android-compose")
        self.assertEqual(r.details["name"], "Notes Pro")
        self.assertTrue(has(r, 'ui: "Notes"'))
        self.assertFalse(has(r, "Installed"))

    def test_java_android(self):
        r = P("Make an Android app in Java called Counter that shows the count")
        self.assertEqual(r.details["kind"], "android-java")

    def test_windows_python_gui_buttons(self):
        r = P('Create a Windows app called Todo with a button labeled "Add" and a list')
        self.assertEqual(r.details["kind"], "python-gui")
        self.assertEqual(r.details["name"], "Todo")
        self.assertTrue(has(r, 'ui: "Add"'))

    def test_csharp_winforms(self):
        r = P("Make a C# Windows Forms app named Expense Tracker that shows the total")
        self.assertEqual(r.details["kind"], "dotnet-winforms")
        self.assertEqual(r.details["name"], "Expense Tracker")

    def test_qt_professional_picks_python_qt(self):
        r = P("Professional Qt desktop app in Python")
        self.assertEqual(r.details["kind"], "python-qt")

    def test_qt_falls_back_when_not_installed_and_reports_it(self):
        r = P("Professional Qt desktop app in Python", None, [k for k in KINDS if k != "python-qt"])
        self.assertEqual(r.details["kind"], "python-gui")
        self.assertIn("python-qt", r.log)

    def test_website_with_quoted_title(self):
        r = P('Build a website called Recipe Book with a search field and a title "Recipes"')
        self.assertEqual(r.details["kind"], "web-app")
        self.assertEqual(r.details["name"], "Recipe Book")
        self.assertTrue(has(r, 'ui: "Recipes"'))

    def test_react_picks_web_react(self):
        r = P("Make a React web app called Habit Tracker")
        self.assertEqual(r.details["kind"], "web-react")

    def test_react_falls_back_to_web_app_when_missing(self):
        r = P("Make a React web app called Habit Tracker", None, [k for k in KINDS if k != "web-react"])
        self.assertEqual(r.details["kind"], "web-app")

    def test_android_game_is_webview(self):
        r = P("Make a simple snake game for Android phones called Snake Run")
        self.assertEqual(r.details["kind"], "android-webview")

    def test_pygame_desktop_game(self):
        r = P("Write a pygame arcade game for Windows called Space Dodge")
        self.assertEqual(r.details["kind"], "python-game")

    def test_cli_behaviour_gets_run_template(self):
        r = P("Create a Python CLI tool called Summer that adds two numbers")
        self.assertEqual(r.details["kind"], "python-cli")
        self.assertTrue(has(r, 'run: "<command with example args>" => "<expected output regex>"'))

    def test_cli_example_becomes_run_check(self):
        r = P("Create a Python CLI tool called Calc. Example: `calc 2 3 -> 5`")
        self.assertEqual(r.details["kind"], "python-cli")
        self.assertTrue(has(r, 'run: "calc 2 3" => "5"'))

    def test_go_cli(self):
        r = P("Write a Go command line program called Wordcount that counts words")
        self.assertEqual(r.details["kind"], "go-cli")

    def test_flow_tap_and_expect(self):
        r = P('Create a Windows app called Todo. When I tap "Add" it shows "Milk" in the list.')
        self.assertTrue(has(r, 'flow: tap "Add"; expect "Milk"'))

    def test_vague_words_need_manual_proof(self):
        r = P("Create a fast, modern, dark-themed web app called Notes")
        self.assertEqual(r.details["kind"], "web-app")
        self.assertTrue(has(r, "manual proof: <where implemented>"))

    def test_file_and_decimals_checks(self):
        r = P("Create a Python CLI called Money that prints totals with 2 decimals and saves them to report.txt")
        self.assertEqual(r.details["kind"], "python-cli")
        self.assertTrue(has(r, r'out: "\d+\.\d{2}"'))
        self.assertTrue(has(r, 'file: "report.txt"'))

    def test_no_install_line_when_not_asked(self):
        r = P("Make a Python command line tool that counts words in a file")
        self.assertEqual(r.details["kind"], "python-cli")
        self.assertFalse(has(r, "Installed"))

    def test_hebrew_android(self):
        r = P("צור אפליקציה לאנדרואיד בשם מחשבון טיפ שמחשבת טיפ")
        self.assertTrue(r.ok)
        self.assertEqual(r.details["kind"], "android-webview")
        self.assertEqual(r.details["name"], "מחשבון טיפ")
        self.assertTrue(has(r, 'ui: "מחשבון טיפ"'))

    def test_hebrew_desktop_button(self):
        r = P('צור אפליקציה לשולחן העבודה עם כפתור "הוסף"')
        self.assertEqual(r.details["kind"], "python-gui")
        self.assertTrue(has(r, 'ui: "הוסף"'))

    def test_generic_request_defaults_to_web_app(self):
        r = P("Make something useful")
        self.assertEqual(r.details["kind"], "web-app")

    def test_only_installed_kinds_returned(self):
        r = P(TIP, None, [k for k in KINDS if k != "android-webview"])
        self.assertEqual(r.details["kind"], "android-compose")

    def test_no_kinds_is_failure(self):
        self.assertFalse(P("make an app", None, []).ok)

    def test_demands_file_append_keeps_lines_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "DEMANDS.md"
            f.write_text('# keep me\n- [x] Old line | ui: "Old"\n', encoding="utf-8")
            P(TIP, tmp)
            first = f.read_text(encoding="utf-8")
            self.assertIn('- [x] Old line | ui: "Old"', first)
            self.assertIn("Calculates the tip", first)
            P(TIP, tmp)
            self.assertEqual(f.read_text(encoding="utf-8"), first)
            self.assertEqual(first.count("App launches and shows real content"), 1)

    def test_every_draft_line_parses_with_a_real_check(self):
        texts = [TIP, 'Create a Windows app called Todo. When I tap "Add" it shows "Milk" in the list.',
                 "Create a Python CLI tool called Calc. Example: `calc 2 3 -> 5`",
                 "Create a fast, modern, dark-themed web app called Notes",
                 "Create a Python CLI called Money that prints totals with 2 decimals and saves them to report.txt"]
        for t in texts:
            parsed = demands.parse_text("\n".join(lines(P(t))))
            self.assertTrue(parsed)
            for dm in parsed:
                self.assertTrue(dm["checks"], dm["text"])
                self.assertNotIn("unknown", [k for k, _ in dm["checks"]], dm["text"])


if __name__ == "__main__":
    unittest.main()
