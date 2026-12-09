# __APP_NAME__

C++17 command-line task list. Built with CMake and MinGW-w64 g++. The exe needs no DLLs from the toolchain.

## Layout
- `src/store.hpp`, `src/store.cpp`: pure task logic (library `__APP_IDENT___core`). No I/O here.
- `src/main.cpp`: command parsing and file I/O (`help`, `add`, `list`, `done`).
- `tests/test_store.cpp`: unit tests, prints "N tests passed".
- `CMakeLists.txt`: targets `__APP_SLUG__` (app), `__APP_SLUG__-tests`, and `enable_testing()` / `add_test`.

## Build and run
    cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
    cmake --build build -j
    ctest --test-dir build --output-on-failure
    build\__APP_SLUG__.exe help

## How to extend
1. New logic: add methods to `src/store.hpp` and `src/store.cpp`. Keep them free of I/O.
2. New test: add a `static void test_...()` function to `tests/test_store.cpp` and one row in the `cases[]` table.
3. New source file: add it to `add_library(__APP_IDENT___core ...)` in `CMakeLists.txt`.
4. New command: add a `cmd_<name>` function in `src/main.cpp` and one `if (cmd == "<name>")` line in `main()`. Add it to `print_help()`.
5. Data file location: set `APPFORGE_DATA_DIR` to change it (used by smoke tests).
