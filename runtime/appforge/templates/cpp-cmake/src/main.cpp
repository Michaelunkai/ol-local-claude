// __APP_NAME__ - command-line task list.
//   __APP_SLUG__ help
//   __APP_SLUG__ add <text...>
//   __APP_SLUG__ list
//   __APP_SLUG__ done <id>
// Data file: $APPFORGE_DATA_DIR/tasks.txt, else %APPDATA%/__APP_SLUG__/tasks.txt, else ./tasks.txt

#include "store.hpp"

#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <system_error>

namespace fs = std::filesystem;
using __APP_IDENT__::Store;

static fs::path data_file() {
    fs::path dir = ".";
    if (const char* override_dir = std::getenv("APPFORGE_DATA_DIR"); override_dir && *override_dir) {
        dir = override_dir;
    } else if (const char* appdata = std::getenv("APPDATA"); appdata && *appdata) {
        dir = fs::path(appdata) / "__APP_SLUG__";
    }
    return dir / "tasks.txt";
}

static Store load_store() {
    std::ifstream in(data_file(), std::ios::binary);
    if (!in) return Store{};  // first run: no file yet
    std::stringstream buffer;
    buffer << in.rdbuf();
    return Store::parse(buffer.str());
}

static bool save_store(const Store& store) {
    const fs::path file = data_file();
    std::error_code ec;
    if (file.has_parent_path()) fs::create_directories(file.parent_path(), ec);
    std::ofstream out(file, std::ios::binary | std::ios::trunc);
    if (!out) return false;
    out << store.serialize();
    return static_cast<bool>(out);
}

static int print_help() {
    std::cout << "__APP_NAME__ - keep a task list\n"
              << "Usage:\n"
              << "  __APP_SLUG__ help             show this text\n"
              << "  __APP_SLUG__ add <text...>    add a task\n"
              << "  __APP_SLUG__ list             list tasks with ids\n"
              << "  __APP_SLUG__ done <id>        mark a task done\n";
    return 0;
}

static int cmd_add(int argc, char** argv) {
    std::string text;
    for (int i = 2; i < argc; ++i) {
        if (!text.empty()) text += ' ';
        text += argv[i];
    }
    Store store = load_store();
    const int id = store.add(text);
    if (id == 0) {
        std::cerr << "Nothing to add. Usage: __APP_SLUG__ add <text...>\n";
        return 1;
    }
    if (!save_store(store)) {
        std::cerr << "Could not write " << data_file().string() << "\n";
        return 1;
    }
    std::cout << "Added #" << id << ": " << text << "\n";
    return 0;
}

static int cmd_list() {
    const Store store = load_store();
    if (store.tasks().empty()) {
        std::cout << "No tasks yet. Add one with: __APP_SLUG__ add <text>\n";
        return 0;
    }
    for (const auto& task : store.tasks()) {
        std::cout << (task.done ? "[x] " : "[ ] ") << task.id << "  " << task.text << "\n";
    }
    std::cout << store.open_count() << " open\n";
    return 0;
}

static int cmd_done(int argc, char** argv) {
    if (argc < 3) {
        std::cerr << "Usage: __APP_SLUG__ done <id>\n";
        return 1;
    }
    int id = 0;
    try {
        id = std::stoi(argv[2]);
    } catch (...) {
        id = 0;
    }
    Store store = load_store();
    if (!store.mark_done(id)) {
        std::cerr << "No task with id " << argv[2] << ". Run __APP_SLUG__ list.\n";
        return 1;
    }
    if (!save_store(store)) {
        std::cerr << "Could not write " << data_file().string() << "\n";
        return 1;
    }
    std::cout << "Done #" << id << "\n";
    return 0;
}

int main(int argc, char** argv) {
    if (argc < 2) return print_help();
    const std::string cmd = argv[1];
    if (cmd == "help" || cmd == "--help" || cmd == "-h") return print_help();
    if (cmd == "add") return cmd_add(argc, argv);
    if (cmd == "list") return cmd_list();
    if (cmd == "done") return cmd_done(argc, argv);
    std::cerr << "Unknown command: " << cmd << "\n";
    print_help();
    return 2;
}
