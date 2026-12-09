"""Tests for demands.py. Run: cd appforge && python -m unittest tests.test_demands -v"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import demands  # noqa: E402
from common import Result  # noqa: E402


def _proj(md_text=None, files=None):
    tmp = tempfile.TemporaryDirectory()
    d = Path(tmp.name)
    if md_text is not None:
        (d / "DEMANDS.md").write_bytes(md_text.encode("utf-8"))
    for rel, content in (files or {}).items():
        p = d / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content.encode("utf-8"))
    return tmp, d


class ParseTests(unittest.TestCase):
    def test_parse_formats(self):
        text = (
            "# comment line\n"
            "\n"
            "- [ ] Shows title | ui: \"My Tasks\"\n"
            "- [X] Done thing | out: \"ok|fine\"\n"
            "- [ ] Runs | run: \"python -m calc 2 3\" => \"^5$\"\n"
            "- [ ] No check here\n"
            "- [ ] Multi | file: out/r.txt | manual proof: ui/Theme.kt\n"
            "- [ ] Flow | flow: tap \"Add\"; type \"Milk\"; expect \"Milk\"\n"
        )
        rows = demands.parse_text(text)
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0]["line_no"], 3)
        self.assertEqual(rows[0]["text"], "Shows title")
        self.assertEqual(rows[0]["checks"], [("ui", "My Tasks")])
        self.assertFalse(rows[0]["done"])
        self.assertTrue(rows[1]["done"])
        self.assertEqual(rows[1]["checks"], [("out", "ok|fine")])
        self.assertEqual(rows[2]["checks"], [("run", ("python -m calc 2 3", "^5$"))])
        self.assertEqual(rows[3]["checks"], [])
        self.assertEqual(rows[4]["checks"], [("file", "out/r.txt"), ("manual", "ui/Theme.kt")])
        self.assertEqual(rows[4]["proof"], "ui/Theme.kt")
        self.assertEqual(rows[5]["checks"][0][0], "flow")

    def test_parse_tolerates_unquoted_and_spacing(self):
        rows = demands.parse_text("-   [ ]   Adds   |  ui:   Save  \n")
        self.assertEqual(rows[0]["text"], "Adds")
        self.assertEqual(rows[0]["checks"], [("ui", "Save")])


class CheckTests(unittest.TestCase):
    def test_missing_file_and_zero_demands(self):
        tmp, d = _proj(None)
        with tmp:
            r = demands.check(d, {})
            self.assertFalse(r.ok)
            self.assertIn("Write DEMANDS.md", r.summary)
        tmp, d = _proj("# nothing here\n")
        with tmp:
            r = demands.check(d, {})
            self.assertFalse(r.ok)
            self.assertIn("Write DEMANDS.md", r.summary)

    def test_no_check_fails(self):
        tmp, d = _proj("- [ ] Just words\n")
        with tmp:
            r = demands.check(d, {"stdout": "x"})
            self.assertFalse(r.ok)
            self.assertIn("add a check to this demand", r.log)

    def test_ui_pass_fail_pending(self):
        tmp, d = _proj('- [ ] A | ui: "My Tasks"\n- [ ] B | ui: "Nope"\n- [ ] C | ui: "My Tasks"\n')
        with tmp:
            r = demands.check(d, {"texts": ["my tasks"]})
            st = [x["status"] for x in r.details["demands"]]
            self.assertEqual(st, ["PASS", "FAIL", "PASS"])
            self.assertFalse(r.ok)
        tmp, d = _proj('- [ ] A | ui: "X"\n')
        with tmp:
            r = demands.check(d, {})
            self.assertTrue(r.ok)
            self.assertIn("0/1 PASS, 1 pending, 0 fail", r.summary)
            self.assertEqual(r.details["demands"][0]["status"], "PENDING")
            r2 = demands.check(d, {"installed": True})
            self.assertFalse(r2.ok)
            self.assertEqual(r2.details["demands"][0]["status"], "FAIL")

    def test_out(self):
        tmp, d = _proj('- [ ] G | out: "^Welcome"\n- [ ] H | out: "bye"\n')
        with tmp:
            r = demands.check(d, {"stdout": "hi\nWelcome Bob\n"})
            self.assertEqual([x["status"] for x in r.details["demands"]], ["PASS", "FAIL"])

    def test_run(self):
        py = sys.executable
        md = (f'- [ ] Sum | run: "{py} calc.py" => "^5$"\n'
              f'- [ ] Bad | run: "{py} calc.py" => "^6$"\n'
              f'- [ ] Crash | run: "{py} crash.py"\n')
        tmp, d = _proj(md, {"calc.py": "print(5)\n", "crash.py": "import sys\nprint(5)\nsys.exit(3)\n"})
        with tmp:
            r = demands.check(d, {})
            st = [x["status"] for x in r.details["demands"]]
            self.assertEqual(st, ["PASS", "FAIL", "FAIL"])
            self.assertIn("rc=0 but output did not match", r.details["demands"][1]["reason"])
            self.assertIn("rc=3", r.details["demands"][2]["reason"])

    def test_file(self):
        tmp, d = _proj('- [ ] F1 | file: "out/report.txt"\n- [ ] F2 | file: "empty.txt"\n- [ ] F3 | file: "nofile.txt"\n',
                       {"out/report.txt": "data", "empty.txt": ""})
        with tmp:
            r = demands.check(d, {})
            self.assertEqual([x["status"] for x in r.details["demands"]], ["PASS", "FAIL", "FAIL"])
            self.assertIn("missing", r.details["demands"][2]["reason"])

    def test_flow(self):
        seen = []

        def good(steps):
            seen.append(steps)
            return Result(True, "flow ok summary")

        def bad(steps):
            return Result(False, "expect Milk not found")

        def boom(steps):
            raise RuntimeError("device gone")

        md = '- [ ] Add | flow: tap "Add"; type "Milk"; expect "Milk"\n'
        tmp, d = _proj(md)
        with tmp:
            r = demands.check(d, {"flow_runner": good})
            self.assertTrue(r.ok)
            self.assertIn('expect "Milk"', seen[0])
            self.assertEqual(demands.check(d, {"flow_runner": bad}).details["demands"][0]["status"], "FAIL")
            self.assertEqual(demands.check(d, {"flow_runner": boom}).details["demands"][0]["status"], "FAIL")
            self.assertEqual(demands.check(d, {}).details["demands"][0]["status"], "PENDING")
            r_inst = demands.check(d, {"installed": True})
            self.assertFalse(r_inst.ok)
            self.assertEqual(r_inst.details["demands"][0]["status"], "FAIL")

    def test_manual(self):
        md = ("- [ ] M1 | manual proof: theme colors set in ui/Theme.kt\n"
              "- [ ] M2 | manual proof: \"darkBackground = 0xFF101010\"\n"
              "- [ ] M3 | manual proof: nothing relevant\n"
              "- [ ] M4 | manual proof:\n")
        tmp, d = _proj(md, {"ui/Theme.kt": "val darkBackground = 0xFF101010\n"})
        with tmp:
            r = demands.check(d, {})
            st = [x["status"] for x in r.details["demands"]]
            self.assertEqual(st, ["PASS", "PASS", "FAIL", "FAIL"])
            self.assertIn("needs proof", r.details["demands"][2]["reason"])

    def test_ticking_preserves_rest_byte_for_byte(self):
        md = ("# Title\r\n"
              "- [ ] Shows title | ui: \"Hello\"\r\n"
              "- [ ] Later | ui: \"Missing\"\r\n"
              "- [x] Already | out: \"x\"\r\n"
              "trailing text without newline")
        tmp, d = _proj(md)
        with tmp:
            demands.check(d, {"texts": ["Hello"], "stdout": "x"})
            after = (d / "DEMANDS.md").read_bytes().decode("utf-8")
            self.assertEqual(after, md.replace("- [ ] Shows title", "- [x] Shows title")
                             .replace("- [x] Already | out: \"x\"", "- [x] Already | out: \"x\""))

    def test_report_written_and_summary(self):
        tmp, d = _proj('- [ ] A | ui: "Hi"\n- [ ] B | ui: "Yo"\n')
        with tmp:
            r = demands.check(d, {"texts": ["Hi"]})
            rep = (d / ".appforge" / "demands-report.md").read_text(encoding="utf-8")
            self.assertIn("PASS  D1 A", rep)
            self.assertIn("FAIL  D2 B", rep)
            self.assertIn("1/2 PASS, 0 pending, 1 fail", rep)
            self.assertEqual(r.summary, "1/2 PASS, 0 pending, 1 fail")
            self.assertFalse(r.ok)

    def test_unknown_check_and_never_raises(self):
        tmp, d = _proj('- [ ] X | bogus: "y"\n')
        with tmp:
            r = demands.check(d, None)
            self.assertFalse(r.ok)
            self.assertIn("unknown check", r.log)
            self.assertIsInstance(demands.check(str(d / "nope"), {}), Result)

    def test_run_uses_sandbox_not_real_appdata(self):
        import os
        real = os.environ.get("APPDATA")
        self.assertTrue(real, "APPDATA must be set for this test")
        probe = Path(real) / "x.txt"
        existed = probe.exists()
        script = ("import os, pathlib\n"
                  "p = pathlib.Path(os.environ['APPDATA']) / 'x.txt'\n"
                  "with open(p, 'a') as f:\n"
                  "    f.write('line\\n')\n"
                  "print(sum(1 for _ in open(p)))\n")
        md = f'- [ ] Count | run: "{sys.executable} count.py" => "^1$"\n'
        tmp, d = _proj(md, {"count.py": script})
        with tmp:
            r1 = demands.check(d, {})
            r2 = demands.check(d, {})
            self.assertEqual(r1.details["demands"][0]["status"], "PASS", r1.log)
            self.assertEqual(r2.details["demands"][0]["status"], "PASS", r2.log)
            self.assertEqual(probe.exists(), existed)

    def test_placeholder_fails(self):
        md = ('- [ ] P1 | flow: tap "<input field>"; type "<example input>"; expect "<expected result text>"\n'
              '- [ ] P2 | run: "<command>" => "<regex>"\n'
              '- [ ] P3 | manual proof: <where implemented>\n'
              '- [ ] P4 | ui: "<h1>"\n')
        tmp, d = _proj(md, {"x.txt": "<h1>"})
        with tmp:
            r = demands.check(d, {"texts": ["<h1>"]})
            st = [x["status"] for x in r.details["demands"]]
            self.assertEqual(st, ["FAIL", "FAIL", "FAIL", "PASS"])
            self.assertIn("fill in the placeholder <input field> with the real value from your app",
                          r.details["demands"][0]["reason"])

    def test_cli_main(self):
        tmp, d = _proj('- [ ] A | out: "yes"\n')
        with tmp:
            ev_dir = d / ".appforge" / "evidence"
            ev_dir.mkdir(parents=True)
            (ev_dir / "verify-evidence.json").write_text(json.dumps({"stdout": "yes"}), encoding="utf-8")
            self.assertEqual(demands.main([str(d)]), 0)
            self.assertIn("1/1 PASS", (d / ".appforge" / "demands-report.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
