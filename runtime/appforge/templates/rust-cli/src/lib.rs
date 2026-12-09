//! Pure task-list logic for __APP_NAME__. No file or console I/O in this module,
//! so every rule here is covered by a unit test below.

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Task {
    pub id: u32,
    pub title: String,
    pub done: bool,
}

/// Parse the store format: one task per line as `id|done|title`, done is 0 or 1.
/// Malformed lines are skipped instead of failing the whole file.
pub fn parse(text: &str) -> Vec<Task> {
    text.lines()
        .filter_map(|line| {
            let mut parts = line.splitn(3, '|');
            let id = parts.next()?.trim().parse::<u32>().ok()?;
            let done = match parts.next()?.trim() {
                "1" => true,
                "0" => false,
                _ => return None,
            };
            let title = parts.next()?.trim().to_string();
            if title.is_empty() {
                return None;
            }
            Some(Task { id, title, done })
        })
        .collect()
}

/// Inverse of `parse`. Output always ends with a newline.
pub fn serialize(tasks: &[Task]) -> String {
    let mut out = String::new();
    for t in tasks {
        let flag = if t.done { 1 } else { 0 };
        out.push_str(&format!("{}|{}|{}\n", t.id, flag, t.title));
    }
    out
}

/// Append a task. Ids are max existing id + 1, so ids are never reused.
/// Whitespace in the title is collapsed; an empty title is an error.
pub fn add(tasks: &mut Vec<Task>, title: &str) -> Result<u32, String> {
    let clean = title.split_whitespace().collect::<Vec<_>>().join(" ");
    if clean.is_empty() {
        return Err("task title cannot be empty".to_string());
    }
    let id = tasks.iter().map(|t| t.id).max().unwrap_or(0) + 1;
    tasks.push(Task { id, title: clean, done: false });
    Ok(id)
}

/// Mark the task with `id` as done. Unknown id is an error.
pub fn mark_done(tasks: &mut [Task], id: u32) -> Result<(), String> {
    match tasks.iter_mut().find(|t| t.id == id) {
        Some(t) => {
            t.done = true;
            Ok(())
        }
        None => Err(format!("no task with id {}", id)),
    }
}

/// Human-readable list, one line per task: `[x] 1 buy milk` or `[ ] 2 walk dog`.
pub fn render_list(tasks: &[Task]) -> String {
    if tasks.is_empty() {
        return "No tasks yet. Add one with: add <title>\n".to_string();
    }
    tasks
        .iter()
        .map(|t| format!("[{}] {} {}\n", if t.done { "x" } else { " " }, t.id, t.title))
        .collect()
}

/// Text printed by the `help` command.
pub fn help_text() -> String {
    format!(
        "Usage: {} <command> [args]\n\
         \n\
         Commands:\n\
         \x20 help           show this help\n\
         \x20 add <title>    add a task\n\
         \x20 list           list all tasks\n\
         \x20 done <id>      mark a task as done\n",
        env!("CARGO_PKG_NAME")
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_and_serialize_round_trip() {
        let text = "1|0|buy milk\n2|1|walk dog\n";
        let tasks = parse(text);
        assert_eq!(tasks.len(), 2);
        assert_eq!(tasks[1].title, "walk dog");
        assert!(tasks[1].done);
        assert_eq!(serialize(&tasks), text);
    }

    #[test]
    fn parse_skips_malformed_lines() {
        let tasks = parse("garbage\n3|0|\n4|9|bad flag\n5|0|ok one\n");
        assert_eq!(tasks.len(), 1);
        assert_eq!(tasks[0].id, 5);
    }

    #[test]
    fn add_assigns_increasing_ids_and_collapses_spaces() {
        let mut tasks = Vec::new();
        assert_eq!(add(&mut tasks, "  buy   milk ").unwrap(), 1);
        assert_eq!(add(&mut tasks, "walk dog").unwrap(), 2);
        assert_eq!(tasks[0].title, "buy milk");
        assert!(!tasks[0].done);
    }

    #[test]
    fn add_rejects_blank_title() {
        let mut tasks = Vec::new();
        assert!(add(&mut tasks, "   ").is_err());
        assert!(tasks.is_empty());
    }

    #[test]
    fn mark_done_updates_known_id_and_rejects_unknown() {
        let mut tasks = Vec::new();
        add(&mut tasks, "read book").unwrap();
        assert!(mark_done(&mut tasks, 1).is_ok());
        assert!(tasks[0].done);
        assert!(mark_done(&mut tasks, 42).is_err());
    }

    #[test]
    fn render_shows_checkbox_and_empty_message() {
        assert!(render_list(&[]).contains("No tasks yet"));
        let tasks = vec![Task { id: 1, title: "a".into(), done: true }];
        assert_eq!(render_list(&tasks), "[x] 1 a\n");
    }
}
