"""Unit tests for __APP_NAME__ rules (no window needed)."""
import json
import tempfile
import unittest
from pathlib import Path

from __APP_IDENT__.model import ItemStore


class ItemStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "items.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_add_trims_and_rejects_blank(self):
        store = ItemStore(self.path)
        self.assertTrue(store.add("  Milk  "))
        self.assertFalse(store.add("   "))
        self.assertEqual(store.items, ["Milk"])

    def test_delete_removes_the_right_item(self):
        store = ItemStore(self.path)
        for text in ("Milk", "Eggs", "Bread"):
            store.add(text)
        self.assertEqual(store.delete(1), "Eggs")
        self.assertEqual(store.items, ["Milk", "Bread"])
        with self.assertRaises(IndexError):
            store.delete(5)

    def test_save_then_load_round_trip(self):
        store = ItemStore(self.path)
        store.add("Milk")
        store.add("Eggs")
        store.save()
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["items"], ["Milk", "Eggs"])
        other = ItemStore(self.path)
        other.load()
        self.assertEqual(other.items, ["Milk", "Eggs"])

    def test_load_missing_or_corrupt_file_gives_empty_list(self):
        store = ItemStore(self.path)
        store.load()
        self.assertEqual(store.items, [])
        self.path.write_text("{not json", encoding="utf-8")
        store.load()
        self.assertEqual(store.items, [])


if __name__ == "__main__":
    unittest.main()
