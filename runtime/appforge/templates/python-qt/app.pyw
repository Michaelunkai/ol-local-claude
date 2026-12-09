"""__APP_NAME__ - desktop entry point. Start with: pythonw app.pyw"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from __APP_IDENT__.main_window import run_app  # noqa: E402

if __name__ == "__main__":
    sys.exit(run_app())
