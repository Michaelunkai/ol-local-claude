# __APP_NAME__

A command-line list manager. Items are stored as JSON (default `~/.__APP_SLUG__/data.json`,
or set `APP_DATA_FILE` / pass `--file <path>`).

## Run

    node bin/cli.mjs help
    node bin/cli.mjs add milk
    node bin/cli.mjs list
    node bin/cli.mjs done 1
    npm test

After `npm install -g .` the command `__APP_SLUG__` is available everywhere.

## Layout

- `bin/cli.mjs` - argument parsing (node:util parseArgs) and printing only.
- `src/core.mjs` - pure logic (add, markDone, formatList) and JSON file read/write.
- `test/core.test.mjs` - unit tests for the logic.
- `test/cli.test.mjs` - runs the real CLI in a child process.

## How to extend

1. Add the logic first in `src/core.mjs` as a pure function (take a store, return a new store).
2. Add a test in `test/core.test.mjs` for it. Run `npm test` and expect `# fail 0`.
3. Add a `case` branch in `bin/cli.mjs` (`if (cmd === 'yourcmd') { ... }`) that calls it.
4. Add the command to the `HELP` text in `bin/cli.mjs`.
5. Add a CLI test in `test/cli.test.mjs` that spawns `bin/cli.mjs`.
6. Errors: throw `new Error('clear message with an example')` in core; the CLI prints `Error: <message>` and exits 1.
