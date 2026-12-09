"""Headless widget tests for __APP_NAME__ (QT_QPA_PLATFORM=offscreen, no real screen needed)."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QListWidget, QLabel, QLineEdit, QPushButton, QTabBar  # noqa: E402

from __APP_IDENT__.main_window import MainWindow  # noqa: E402
from __APP_IDENT__.model import ItemStore  # noqa: E402

_app = QApplication.instance() or QApplication([])


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.window = MainWindow(ItemStore(Path(self._tmp.name) / "items.json"))

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def _button(self, text):
        return next(b for b in self.window.findChildren(QPushButton) if b.text() == text)

    def test_title_tabs_and_buttons_have_real_text(self):
        self.assertEqual(self.window.windowTitle(), "__APP_NAME__")
        tabs = self.window.tabs.findChild(QTabBar)
        self.assertEqual([tabs.tabText(i) for i in range(tabs.count())], ["Items", "About"])
        self.assertEqual(self._button("Add").text(), "Add")
        self.assertEqual(self._button("Delete").text(), "Delete")

    def test_add_button_puts_text_in_list_and_updates_heading(self):
        page = self.window.items_page
        page.input.setText("Milk")
        self._button("Add").click()
        items = [page.list_widget.item(i).text() for i in range(page.list_widget.count())]
        self.assertEqual(items, ["Milk"])
        self.assertEqual(page.heading.text(), "Your items (1)")
        self.assertEqual(page.input.text(), "")

    def test_delete_removes_selected_item(self):
        page = self.window.items_page
        page.store.add("Milk")
        page.store.add("Eggs")
        page.refresh()
        page.list_widget.setCurrentRow(0)
        self._button("Delete").click()
        self.assertEqual(page.store.items, ["Eggs"])
        self.assertEqual(page.list_widget.count(), 1)

    def test_menu_has_save_and_quit(self):
        texts = [a.text() for m in self.window.menuBar().actions() for a in (m.menu().actions() if m.menu() else [])]
        self.assertIn("Save", texts)
        self.assertIn("Quit", texts)


if __name__ == "__main__":
    unittest.main()
