"""Unit tests for __APP_NAME__ logic (no GUI needed)."""
import json
import tempfile
import unittest
from pathlib import Path

from __APP_IDENT__.logic import ItemStore, clean_text


class LogicTests(unittest.TestCase):
    def test_clean_text_trims_and_rejects_empty(self):
        self.assertEqual(clean_text("  Milk  "), "Milk")
        with self.assertRaises(ValueError):
            clean_text("   ")

    def test_add_and_delete_in_memory(self):
        store = ItemStore(None)
        store.add("Milk")
        store.add("Eggs")
        self.assertEqual(store.items, ["Milk", "Eggs"])
        self.assertEqual(store.delete(0), "Milk")
        self.assertEqual(store.items, ["Eggs"])
        self.assertEqual(store.count(), 1)

    def test_delete_bad_index_raises(self):
        with self.assertRaises(IndexError):
            ItemStore(None).delete(0)

    def test_persists_json_and_reloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sub" / "items.json"
            ItemStore(path).add("Bread")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), ["Bread"])
            self.assertEqual(ItemStore(path).items, ["Bread"])

    def test_corrupt_file_starts_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "items.json"
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(ItemStore(path).items, [])


if __name__ == "__main__":
    unittest.main()
