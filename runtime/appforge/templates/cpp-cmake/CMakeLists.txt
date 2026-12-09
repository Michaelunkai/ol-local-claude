cmake_minimum_required(VERSION 3.20)
project(__APP_IDENT__ LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release)
endif()

enable_testing()

# Core logic lives in a library so tests and the CLI share one implementation.
# ADD NEW .cpp FILES HERE when you add logic (e.g. src/report.cpp).
add_library(__APP_IDENT___core STATIC
  src/store.cpp
)
target_include_directories(__APP_IDENT___core PUBLIC src)
target_compile_options(__APP_IDENT___core PRIVATE
  $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall -Wextra>
)

# The command-line app. Output: build/__APP_SLUG__.exe
add_executable(__APP_SLUG__ src/main.cpp)
target_link_libraries(__APP_SLUG__ PRIVATE __APP_IDENT___core)
target_compile_options(__APP_SLUG__ PRIVATE
  $<$<CXX_COMPILER_ID:GNU,Clang>:-Wall -Wextra>
)
if(MINGW)
  # Run the exe outside the MinGW bin dir without any libgcc/libstdc++/winpthread DLLs.
  target_link_options(__APP_SLUG__ PRIVATE -static -static-libgcc -static-libstdc++)
endif()

# Unit tests. Output: build/__APP_SLUG__-tests.exe (prints "N tests passed").
add_executable(__APP_SLUG__-tests tests/test_store.cpp)
target_link_libraries(__APP_SLUG__-tests PRIVATE __APP_IDENT___core)
if(MINGW)
  target_link_options(__APP_SLUG__-tests PRIVATE -static -static-libgcc -static-libstdc++)
endif()
add_test(NAME __APP_SLUG__-tests COMMAND __APP_SLUG__-tests)
