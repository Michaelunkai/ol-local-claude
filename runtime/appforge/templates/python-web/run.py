"""Start __APP_NAME__ with uvicorn. Used by the CLI shim and by launch.pyw.

Environment: PORT (default 8000), HOST (default 127.0.0.1), DATA_DB (SQLite file; default
%LOCALAPPDATA%/__APP_SLUG__/items.db so data survives reinstalls).
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "127.0.0.1")
    if not os.environ.get("DATA_DB"):
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "__APP_SLUG__"
        os.environ["DATA_DB"] = str(base / "items.db")
    import uvicorn

    print(f"__APP_NAME__ on http://{host}:{port}/", flush=True)
    uvicorn.run("app.main:app", host=host, port=port, app_dir=str(HERE), log_level="info")


if __name__ == "__main__":
    main()
