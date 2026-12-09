"""__APP_NAME__ window: menu bar, toolbar, status bar, and two tabs (Items, About)."""
from __future__ import annotations

import sys

from PySide6.QtCore import Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QMainWindow, QPushButton, QTabWidget, QToolBar, QVBoxLayout, QWidget)

from .model import ItemStore


class ItemsPage(QWidget):
    """Tab 1: input row (text box + Add), list of items, Delete button for the selected row."""

    status_message = Signal(str)

    def __init__(self, store: ItemStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.heading = QLabel()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Type a new item")
        self.add_button = QPushButton("Add")
        self.delete_button = QPushButton("Delete")
        self.list_widget = QListWidget()

        row = QHBoxLayout()
        row.addWidget(self.input, 1)
        row.addWidget(self.add_button)
        row.addWidget(self.delete_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addLayout(row)
        layout.addWidget(self.list_widget, 1)

        self.add_button.clicked.connect(self.add_item)
        self.input.returnPressed.connect(self.add_item)
        self.delete_button.clicked.connect(self.delete_selected)
        self.refresh()

    def refresh(self) -> None:
        self.list_widget.clear()
        self.list_widget.addItems(self.store.items)
        self.heading.setText(f"Your items ({len(self.store.items)})")

    def add_item(self) -> None:
        if self.store.add(self.input.text()):
            self.input.clear()
            self.refresh()
            self.status_message.emit("Item added")
        else:
            self.status_message.emit("Type some text first")

    def delete_selected(self) -> None:
        row = self.list_widget.currentRow()
        if row < 0:
            self.status_message.emit("Select an item first")
            return
        removed = self.store.delete(row)
        self.refresh()
        self.status_message.emit(f"Deleted: {removed}")


class AboutPage(QWidget):
    """Tab 2: plain information about the app."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        text = QLabel("__APP_NAME__ keeps a list of your items.\n"
                      "Items are saved automatically when you quit or choose Save.")
        layout = QVBoxLayout(self)
        layout.addWidget(text)
        layout.addStretch(1)


class MainWindow(QMainWindow):
    def __init__(self, store: ItemStore | None = None) -> None:
        super().__init__()
        self.setWindowTitle("__APP_NAME__")
        self.resize(640, 480)
        self.store = store or ItemStore()
        self.store.load()

        self.items_page = ItemsPage(self.store)
        self.about_page = AboutPage()
        self.tabs = QTabWidget()
        self.tabs.addTab(self.items_page, "Items")
        self.tabs.addTab(self.about_page, "About")
        self.setCentralWidget(self.tabs)

        self._build_menus()
        self._build_toolbar()
        self.statusBar().showMessage("Ready")
        self.items_page.status_message.connect(self.statusBar().showMessage)

    def _build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("File")
        save_action = file_menu.addAction("Save")
        save_action.setShortcut(QKeySequence("Ctrl+S"))
        save_action.triggered.connect(self.save_data)
        file_menu.addSeparator()
        quit_action = file_menu.addAction("Quit")
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.triggered.connect(self.close)

        help_menu = self.menuBar().addMenu("Help")
        about_action = help_menu.addAction("About")
        about_action.triggered.connect(lambda: self.tabs.setCurrentWidget(self.about_page))

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Main")
        toolbar.setObjectName("main_toolbar")
        self.addToolBar(toolbar)
        toolbar.addAction("Save", self.save_data)
        toolbar.addAction("Add item", self.items_page.add_item)

    def save_data(self) -> None:
        try:
            self.store.save()
            self.statusBar().showMessage(f"Saved to {self.store.path}")
        except OSError as exc:
            self.statusBar().showMessage(f"Save failed: {exc}")

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        self.save_data()
        super().closeEvent(event)


def run_app() -> int:
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    app.setApplicationName("__APP_NAME__")
    window = MainWindow()
    window.show()
    return app.exec()
