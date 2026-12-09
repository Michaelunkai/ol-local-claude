#include "store.hpp"

#include <sstream>

namespace __APP_IDENT__ {

std::string clean_text(const std::string& raw) {
    std::string out;
    out.reserve(raw.size());
    for (char c : raw) {
        out += (c == '\t' || c == '\r' || c == '\n') ? ' ' : c;
    }
    const auto first = out.find_first_not_of(' ');
    if (first == std::string::npos) return "";
    const auto last = out.find_last_not_of(' ');
    return out.substr(first, last - first + 1);
}

Store Store::parse(const std::string& content) {
    Store store;
    std::istringstream in(content);
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        const auto t1 = line.find('\t');
        if (t1 == std::string::npos) continue;
        const auto t2 = line.find('\t', t1 + 1);
        if (t2 == std::string::npos) continue;

        Task task;
        try {
            task.id = std::stoi(line.substr(0, t1));
        } catch (...) {
            continue;  // not a number: skip the broken line, keep the rest
        }
        task.done = line.substr(t1 + 1, t2 - t1 - 1) == "1";
        task.text = line.substr(t2 + 1);
        if (task.id <= 0 || task.text.empty()) continue;

        store.tasks_.push_back(task);
        if (task.id >= store.next_id_) store.next_id_ = task.id + 1;
    }
    return store;
}

std::string Store::serialize() const {
    std::string out;
    for (const auto& task : tasks_) {
        out += std::to_string(task.id) + '\t' + (task.done ? "1" : "0") + '\t' + task.text + '\n';
    }
    return out;
}

int Store::add(const std::string& text) {
    const std::string clean = clean_text(text);
    if (clean.empty()) return 0;
    tasks_.push_back(Task{next_id_, false, clean});
    return next_id_++;
}

bool Store::mark_done(int id) {
    for (auto& task : tasks_) {
        if (task.id == id) {
            task.done = true;
            return true;
        }
    }
    return false;
}

std::size_t Store::open_count() const {
    std::size_t count = 0;
    for (const auto& task : tasks_) {
        if (!task.done) ++count;
    }
    return count;
}

}  // namespace __APP_IDENT__
