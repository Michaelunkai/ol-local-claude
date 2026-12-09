"""tkinter window for __APP_NAME__. Layout: header, input row, list, status + Delete."""
import json
import os
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from .logic import ItemStore, default_store_path

APP_TITLE = "__APP_NAME__"


class MainScreen(ttk.Frame):
    def __init__(self, master, store: ItemStore):
        super().__init__(master, padding=12)
        self.store = store
        self.grid(row=0, column=0, sticky="nsew")
        self.columnconfigure(1, weight=1)
        self.rowconfigure(2, weight=1)

        ttk.Label(self, text=APP_TITLE, font=("Segoe UI", 16, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))

        ttk.Label(self, text="New item:").grid(row=1, column=0, sticky="w")
        self.entry_var = tk.StringVar()
        entry = ttk.Entry(self, textvariable=self.entry_var)
        entry.grid(row=1, column=1, sticky="ew", padx=6)
        entry.bind("<Return>", lambda _e: self.add_item())
        ttk.Button(self, text="Add", command=self.add_item).grid(row=1, column=2, sticky="ew")

        self.listbox = tk.Listbox(self, height=12)
        self.listbox.grid(row=2, column=0, columnspan=3, sticky="nsew", pady=8)

        bottom = ttk.Frame(self)
        bottom.grid(row=3, column=0, columnspan=3, sticky="ew")
        bottom.columnconfigure(0, weight=1)
        self.status_var = tk.StringVar()
        ttk.Label(bottom, textvariable=self.status_var).grid(row=0, column=0, sticky="w")
        ttk.Button(bottom, text="Delete", command=self.delete_item).grid(row=0, column=1, sticky="e")

        self.refresh()

    def refresh(self):
        self.listbox.delete(0, "end")
        for item in self.store.items:
            self.listbox.insert("end", item)
        self.status_var.set(f"Items: {self.store.count()}")

    def add_item(self):
        try:
            self.store.add(self.entry_var.get())
        except ValueError as exc:
            self.status_var.set(str(exc))
            return
        except OSError as exc:
            self.status_var.set(f"Could not save: {exc}")
            return
        self.entry_var.set("")
        self.refresh()

    def delete_item(self):
        selected = self.listbox.curselection()
        if not selected:
            self.status_var.set("Select an item in the list first.")
            return
        try:
            self.store.delete(selected[0])
        except OSError as exc:
            self.status_var.set(f"Could not save: {exc}")
            return
        self.refresh()


def widget_texts(root) -> list:
    """Visible text of every widget in the tree (labels, buttons, list rows, title)."""
    out = [root.title()]

    def walk(w):
        keys = w.keys()
        if "text" in keys:
            out.append(str(w.cget("text")))
        if "textvariable" in keys and str(w.cget("textvariable")):
            out.append(str(root.getvar(str(w.cget("textvariable")))))
        if isinstance(w, tk.Listbox):
            out.extend(str(x) for x in w.get(0, "end"))
        for child in w.winfo_children():
            walk(child)

    walk(root)
    seen = []
    for t in out:
        t = t.strip()
        if t and t not in seen:
            seen.append(t)
    return seen


def _dump_probe(root, path: str):
    """Only when APPFORGE_PROBE is set (appforge smoke): write the real widget texts."""
    tmp = Path(path + ".tmp")
    tmp.write_text(json.dumps({"texts": widget_texts(root)}), encoding="utf-8")
    os.replace(tmp, path)


def run_app():
    store = ItemStore(default_store_path())
    root = tk.Tk()
    root.title(APP_TITLE)
    root.geometry("460x420")
    root.minsize(360, 300)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(0, weight=1)
    MainScreen(root, store)
    probe = os.environ.get("APPFORGE_PROBE")
    if probe:
        root.after(1500, lambda: _dump_probe(root, probe))
    root.mainloop()
