use std::fs;
use std::path::PathBuf;
use std::process::Command;

/// Run the real binary with an isolated data dir. Returns (success, stdout).
fn run_app(data_dir: &PathBuf, args: &[&str]) -> (bool, String) {
    let out = Command::new(env!("CARGO_BIN_EXE___APP_SLUG__"))
        .args(args)
        .env("APP_DATA_DIR", data_dir)
        .output()
        .expect("failed to start the app binary");
    (out.status.success(), String::from_utf8_lossy(&out.stdout).to_string())
}

fn fresh_dir(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("__APP_SLUG__-test-{}-{}", name, std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).expect("cannot create temp dir");
    dir
}

#[test]
fn add_then_list_shows_the_task() {
    let dir = fresh_dir("add-list");
    let (ok, out) = run_app(&dir, &["add", "buy milk"]);
    assert!(ok, "add failed");
    assert!(out.contains("Added #1"), "unexpected add output: {}", out);
    let (ok, out) = run_app(&dir, &["list"]);
    assert!(ok);
    assert!(out.contains("buy milk"), "list missing task: {}", out);
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn done_marks_the_task_checked() {
    let dir = fresh_dir("done");
    run_app(&dir, &["add", "walk dog"]);
    let (ok, _) = run_app(&dir, &["done", "1"]);
    assert!(ok, "done failed");
    let (_, out) = run_app(&dir, &["list"]);
    assert!(out.contains("[x] 1 walk dog"), "task not checked: {}", out);
    let _ = fs::remove_dir_all(&dir);
}

#[test]
fn unknown_command_exits_with_error() {
    let dir = fresh_dir("unknown");
    let (ok, _) = run_app(&dir, &["bogus"]);
    assert!(!ok, "unknown command must fail");
    let _ = fs::remove_dir_all(&dir);
}
