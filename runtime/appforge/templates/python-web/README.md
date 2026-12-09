# __APP_NAME__

A small web app: FastAPI (JSON API + HTML page), Jinja2 template, SQLite storage (stdlib sqlite3),
pytest tests. Runs on your PC at http://127.0.0.1:8000/ by default.

## Layout
- `app/main.py`   routes: `/` page, `/health`, `/api/items` GET/POST, `/api/items/{id}` DELETE
- `app/store.py`  all SQLite code (path from env `DATA_DB`)
- `templates/index.html`  the page (list + add form + remove buttons, plain JS calling the API)
- `tests/`        pytest tests with FastAPI TestClient (run from the project folder)
- `run.py`        starts the server (env PORT, HOST, DATA_DB)
- `launch.pyw`    Start-menu launcher: free port, starts the server, opens the browser

## Usage
    pip install --user -r requirements.txt
    python run.py                 # then open http://127.0.0.1:8000/
    python -m pytest -q tests     # tests

## How to extend
1. Data: add a function in `app/store.py` (use `with con:` to commit, close the connection).
2. Input: add a pydantic model in `app/main.py` (validate with `Field` and `field_validator`).
3. Route: add `@app.get/post/delete(...)` in `app/main.py`; return dicts or pydantic models.
4. Page: edit `templates/index.html`. The page text is server-rendered by Jinja (`{{ value }}`).
5. Test: add a test in `tests/test_api.py` using the `client` fixture, then run pytest.
6. Demand: add a `DEMANDS.md` line naming visible text, e.g. `ui: "Some heading"`.
