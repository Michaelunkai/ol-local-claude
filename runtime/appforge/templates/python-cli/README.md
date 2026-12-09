# __APP_NAME__

A small command-line task list. Tasks are saved in `tasks.json`.

## Use it

    python -m __APP_IDENT__ add buy milk
    python -m __APP_IDENT__ list
    python -m __APP_IDENT__ done 1
    python -m __APP_IDENT__ list --all

After `pip install .` the command is `__APP_SLUG__`.

Data folder: `--data-dir DIR`, else the env var named after the package in capitals plus `_HOME`, else your home folder (`.__APP_SLUG__`).

## Test

    python -m unittest discover -s tests -v

(or `python -m pytest -q` if pytest is installed)

## How to extend

Where logic goes:

- `__APP_IDENT__/core.py` - plain functions: data in, data out. Every rule lives here.
- `__APP_IDENT__/cli.py` - argparse only: one `sub.add_parser(...)` in `build_parser()` plus one `elif` branch in `main()`.
- `tests/` - unittest. Core tests call core functions; CLI tests call `main([...])`.

Example: add a `search` command.

1. `core.py`: `def search_tasks(path, word): return [t for t in load_tasks(path) if word.lower() in t["text"].lower()]`
2. `cli.py` `build_parser()`: `s = sub.add_parser("search", help="find tasks"); s.add_argument("word")`
3. `cli.py` `main()`: `elif args.command == "search":` then print each matching `core.format_task(t)`.
4. `tests/test_cli.py`: call `run_cli("--data-dir", tmp, "search", "milk")` and assert the text is in the output.
5. Run the tests again. A test count of 0 means nothing ran.
