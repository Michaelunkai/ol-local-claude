#pragma once

#include <cstddef>
#include <string>
#include <vector>

namespace __APP_IDENT__ {

struct Task {
    int id = 0;
    bool done = false;
    std::string text;
};

// Pure task-list logic: no files, no console. Persisted as lines "id<TAB>0|1<TAB>text".
class Store {
public:
    static Store parse(const std::string& content);
    std::string serialize() const;

    int add(const std::string& text);   // returns the new id, or 0 if the text is blank
    bool mark_done(int id);             // false if no task has that id
    std::size_t open_count() const;     // tasks not yet done
    const std::vector<Task>& tasks() const { return tasks_; }

private:
    std::vector<Task> tasks_;
    int next_id_ = 1;
};

// Trims spaces and turns tabs/newlines into spaces so one task is always one line.
std::string clean_text(const std::string& raw);

}  // namespace __APP_IDENT__
