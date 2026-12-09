import tempfile
import unittest
from pathlib import Path

from __APP_IDENT__ import core


class CoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "tasks.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_add_then_list_returns_task(self):
        t = core.add_task(self.path, "  buy milk  ")
        self.assertEqual(t["id"], 1)
        self.assertEqual(t["text"], "buy milk")
        self.assertEqual([x["text"] for x in core.list_tasks(self.path)], ["buy milk"])

    def test_ids_increase(self):
        a = core.add_task(self.path, "one")
        b = core.add_task(self.path, "two")
        self.assertEqual((a["id"], b["id"]), (1, 2))

    def test_complete_hides_from_open_list_but_not_from_all(self):
        core.add_task(self.path, "pay rent")
        core.complete_task(self.path, 1)
        self.assertEqual(core.list_tasks(self.path), [])
        self.assertTrue(core.list_tasks(self.path, include_done=True)[0]["done"])

    def test_empty_text_is_rejected(self):
        with self.assertRaises(ValueError):
            core.add_task(self.path, "   ")

    def test_unknown_id_raises_key_error(self):
        with self.assertRaises(KeyError):
            core.complete_task(self.path, 99)

    def test_broken_json_raises_value_error(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            core.load_tasks(self.path)
