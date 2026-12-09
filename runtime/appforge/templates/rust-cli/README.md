# __APP_NAME__

A command-line task list written in Rust. Standard library only, so it builds offline.

## Commands

    __APP_SLUG__ help
    __APP_SLUG__ add <title>
    __APP_SLUG__ list
    __APP_SLUG__ done <id>

Tasks are stored one per line in `tasks.txt`. The folder is `APP_DATA_DIR` if that
environment variable is set, otherwise `%APPDATA%\__APP_SLUG__`.

## Layout

- `src/lib.rs`   pure logic (parse, add, mark_done, render) with unit tests
- `src/main.rs`  argument handling and file I/O only
- `tests/cli.rs` runs the real binary end to end

## Build and test

    cargo build --release
    cargo test --release

## How to extend

1. New pure rule: add a function to `src/lib.rs` and a `#[test]` next to it. Run `cargo test`.
2. New command: add a match arm in `run()` in `src/main.rs`, and print its help line in
   `help_text()` in `src/lib.rs`.
3. New end-to-end check: add a `#[test]` in `tests/cli.rs` that calls `run_app(...)`.
4. External crates are allowed. Add them under `[dependencies]` in `Cargo.toml` and cargo
   downloads them on the next build. Keep the logic in `lib.rs` so it stays testable.
5. Install a new build: `cargo install --path . --force`.
