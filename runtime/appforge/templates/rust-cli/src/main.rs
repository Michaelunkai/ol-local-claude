use std::env;
use std::fs;
use std::path::PathBuf;
use std::process::ExitCode;

use __APP_IDENT__::{add, help_text, mark_done, parse, render_list, serialize, Task};

/// Where the task file lives. Set APP_DATA_DIR to override (tests and smoke runs do this).
/// Default: %APPDATA%\<app>\tasks.txt on Windows, $HOME/<app>/tasks.txt elsewhere.
fn data_file() -> PathBuf {
    let dir = match env::var("APP_DATA_DIR") {
        Ok(d) if !d.trim().is_empty() => PathBuf::from(d),
        _ => {
            let base = env::var("APPDATA")
                .or_else(|_| env::var("HOME"))
                .unwrap_or_else(|_| ".".to_string());
            PathBuf::from(base).join(env!("CARGO_PKG_NAME"))
        }
    };
    dir.join("tasks.txt")
}

fn load(path: &PathBuf) -> Vec<Task> {
    match fs::read_to_string(path) {
        Ok(text) => parse(&text),
        Err(_) => Vec::new(), // no file yet means no tasks
    }
}

fn save(path: &PathBuf, tasks: &[Task]) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| format!("cannot create data dir: {}", e))?;
    }
    fs::write(path, serialize(tasks)).map_err(|e| format!("cannot write {}: {}", path.display(), e))
}

fn run(args: &[String]) -> Result<String, String> {
    let cmd = args.first().map(|s| s.as_str()).unwrap_or("help");
    match cmd {
        "help" | "-h" | "--help" => Ok(help_text()),
        "list" => Ok(render_list(&load(&data_file()))),
        "add" => {
            let title = args[1..].join(" ");
            let path = data_file();
            let mut tasks = load(&path);
            let id = add(&mut tasks, &title)?;
            save(&path, &tasks)?;
            Ok(format!("Added #{}: {}\n", id, title.trim()))
        }
        "done" => {
            let raw = args.get(1).ok_or("usage: done <id>")?;
            let id: u32 = raw.parse().map_err(|_| format!("id must be a number, got '{}'", raw))?;
            let path = data_file();
            let mut tasks = load(&path);
            mark_done(&mut tasks, id)?;
            save(&path, &tasks)?;
            Ok(format!("Marked #{} done\n", id))
        }
        other => Err(format!("unknown command '{}'. Run: help", other)),
    }
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args().skip(1).collect();
    match run(&args) {
        Ok(out) => {
            print!("{}", out);
            ExitCode::SUCCESS
        }
        Err(msg) => {
            eprintln!("error: {}", msg);
            ExitCode::FAILURE
        }
    }
}
