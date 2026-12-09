import contextlib
import io
import tempfile
import unittest

from __APP_IDENT__.cli import main


def run_cli(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data = ["--data-dir", self._tmp.name]

    def tearDown(self):
        self._tmp.cleanup()

    def test_add_prints_confirmation(self):
        code, out, _ = run_cli(*self.data, "add", "buy", "milk")
        self.assertEqual(code, 0)
        self.assertIn("Added #1: buy milk", out)

    def test_list_shows_added_task(self):
        run_cli(*self.data, "add", "walk dog")
        code, out, _ = run_cli(*self.data, "list")
        self.assertEqual(code, 0)
        self.assertIn("walk dog", out)

    def test_done_then_list_hides_it_unless_all(self):
        run_cli(*self.data, "add", "call mom")
        code, out, _ = run_cli(*self.data, "done", "1")
        self.assertEqual(code, 0)
        self.assertIn("Done #1", out)
        _, open_out, _ = run_cli(*self.data, "list")
        self.assertNotIn("call mom", open_out)
        _, all_out, _ = run_cli(*self.data, "list", "--all")
        self.assertIn("[x] 1: call mom", all_out)

    def test_done_unknown_id_fails_with_message(self):
        code, _, err = run_cli(*self.data, "done", "42")
        self.assertEqual(code, 1)
        self.assertIn("no task with id 42", err)

    def test_help_exits_zero(self):
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(io.StringIO()):
            main(["--help"])
        self.assertEqual(cm.exception.code, 0)
