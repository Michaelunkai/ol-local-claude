# Rust CLI argument parsing without clap (std::env::args)

## When to use
A small Rust tool with a few subcommands and flags, where pulling in clap is not wanted for compile time or binary size.

## Files to change
- `src/main.rs` - replace the body with the code below (it calls `run` from the lib, or keep everything in main).

## Code
```rust
use std::env;
use std::process::ExitCode;

#[derive(Debug, PartialEq)]
enum Command {
    Add(String),
    List { done_only: bool },
    Version,
    Help,
}

#[derive(Debug, PartialEq)]
struct UsageError(String);

fn parse(args: &[String]) -> Result<Command, UsageError> {
    let mut it = args.iter().map(String::as_str);
    match it.next() {
        None | Some("-h") | Some("--help") | Some("help") => Ok(Command::Help),
        Some("-V") | Some("--version") => Ok(Command::Version),
        Some("add") => {
            let text: Vec<&str> = it.collect();
            if text.is_empty() {
                Err(UsageError("add needs text".into()))
            } else {
                Ok(Command::Add(text.join(" ")))
            }
        }
        Some("list") => {
            let rest: Vec<&str> = it.collect();
            match rest.as_slice() {
                [] => Ok(Command::List { done_only: false }),
                ["--done"] => Ok(Command::List { done_only: true }),
                other => Err(UsageError(format!("unknown list option: {}", other.join(" ")))),
            }
        }
        Some(other) => Err(UsageError(format!("unknown command: {other}"))),
    }
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().skip(1).collect();
    match parse(&args) {
        Ok(Command::Version) => {
            println!("tasks {}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        Ok(Command::Help) => {
            println!("usage: tasks [add TEXT... | list [--done] | --version]");
            ExitCode::SUCCESS
        }
        Ok(cmd) => {
            println!("{cmd:?}");
            ExitCode::SUCCESS
        }
        Err(UsageError(msg)) => {
            eprintln!("error: {msg}");
            ExitCode::from(2)
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_add_and_list() {
        let v = |xs: &[&str]| xs.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        assert_eq!(parse(&v(&["add", "buy", "milk"])), Ok(Command::Add("buy milk".into())));
        assert_eq!(parse(&v(&["list", "--done"])), Ok(Command::List { done_only: true }));
        assert!(parse(&v(&["bogus"])).is_err());
    }
}
```

## Test idea
`cargo test` runs the `parses_add_and_list` unit test. `cargo run -- --version` must print `tasks 0.1.0` (version from Cargo.toml).

## DEMANDS line example
`run: "cargo run -- add buy milk"` => `"Add(\"buy milk\")"`, and `run: "cargo run -- bogus"` exits with code `2`.

## Pitfalls
- Slice patterns on `&[&str]` (`["--done"]`) need Rust 1.42+; fine on current stable.
- `env::args()` panics on non-UTF-8 arguments; use `args_os()` if input may be arbitrary bytes.
- Keep parsing separate from I/O so `parse` is unit-testable, as above.
