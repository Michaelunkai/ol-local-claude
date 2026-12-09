"""Start-menu launcher for __APP_NAME__: starts the server on a free local port, waits for
/health, then opens the page in the default browser. Runs without a console window."""
import ctypes
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
CREATE_NO_WINDOW = 0x08000000


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def healthy(base: str) -> bool:
    try:
        with urllib.request.urlopen(base + "/health", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def main() -> int:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = dict(os.environ, PORT=str(port), HOST="127.0.0.1")
    subprocess.Popen([sys.executable, str(HERE / "run.py")], cwd=str(HERE), env=env,
                     creationflags=CREATE_NO_WINDOW)
    deadline = time.time() + 40
    while time.time() < deadline:
        if healthy(base):
            webbrowser.open(base + "/")
            return 0
        time.sleep(0.5)
    ctypes.windll.user32.MessageBoxW(0, f"__APP_NAME__ did not start on {base}.\n"
                                        "Run the program from a terminal to see the error.",
                                     "__APP_NAME__", 0x10)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
