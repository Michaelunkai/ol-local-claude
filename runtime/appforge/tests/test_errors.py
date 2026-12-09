"""Tests for appforge errors.py. Run: python -m unittest tests.test_errors -v"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import errors  # noqa: E402

# (real-looking error snippet, substring the top hints must contain)
CASES = [
    ("INSTALL_FAILED_UPDATE_INCOMPATIBLE: Package com.appforge.todo signatures do not match", "adb uninstall"),
    ("Failure [INSTALL_FAILED_VERSION_DOWNGRADE]", "versionCode"),
    ("Failure [INSTALL_PARSE_FAILED_NO_CERTIFICATES: Failed to collect certificates]", "unsigned"),
    ("Failure [INSTALL_FAILED_NO_MATCHING_ABIS: Failed to extract native libraries]", "abiFilters"),
    ("Failure [INSTALL_FAILED_INSUFFICIENT_STORAGE]", "storage is full"),
    ("adb: device unauthorized. This adb server's $ADB_VENDOR_KEYS is not set", "Allow USB debugging"),
    ("adb: no devices/emulators found", "adb devices"),
    ("error: device offline", "adb kill-server"),
    ("FATAL EXCEPTION: main Process: com.appforge.todo, PID: 1234", "crashed on start"),
    ("java.lang.UnsatisfiedLinkError: dlopen failed: library not found", "abiFilters"),
    ("Didn't find class \"com.google.gson.Gson\" on path: DexPathList", "com.google.gson.Gson"),
    ("SDK location not found. Define a valid SDK location with an ANDROID_HOME environment variable", "sdk.dir"),
    ("ERROR: JAVA_HOME is set to an invalid directory: C:\\old\\jdk", "JAVA_HOME"),
    ("class file has wrong version 65.0, should be 61.0\nUnsupported class file major version 65", "JDK"),
    ("Could not resolve com.android.tools.build:gradle:9.9.9.", "libs.versions.toml"),
    ("Plugin [id: 'com.android.application'] was not found", "pluginManagement"),
    ("e: src/main/kotlin/MainActivity.kt:12:5 Unresolved reference: remember", "cannot find 'remember'"),
    ("e: Duplicate class kotlin.collections.jdk8.CollectionsJDK8Kt found in modules", "kotlin-stdlib"),
    ("@Composable invocations can only happen from the context of a @Composable function", "@Composable"),
    ("AAPT: error: resource string/app_title not found.", "strings.xml"),
    ("android:exported needs to be explicitly specified for <activity>", "android:exported"),
    ("Namespace not specified. Specify a namespace in the module's build file", "namespace"),
    ("Manifest merger failed : Attribute application@label value conflicts", "same attribute differently"),
    ("Failed to install the following Android SDK packages as some licences have not been accepted", "sdkmanager --licenses"),
    ("Main.java:5: error: cannot find symbol", "cannot find a name"),
    ("Main.java:9: error: ';' expected", "Missing semicolon"),
    ("Main.java:3: error: class, interface, enum, or record expected", "Unbalanced braces"),
    ("Error: Could not find or load main class com.app.Main", "java cannot find class com.app.Main"),
    ("error[E0425]: cannot find value `x` in this scope", "Rust name not found"),
    ("error: could not find `Cargo.toml` in `C:\\proj` or any parent directory", "Cargo.toml"),
    ("error[E0382]: borrow of moved value: `s`", "clone()"),
    ("error[E0432]: unresolved import `serde`", "Rust import path wrong"),
    ("error: linker `cc` not found", "GNU toolchain"),
    ("./main.go:4:2: \"os\" imported and not used", "Unused import"),
    ("./main.go:9:2: undefined: Foo", "Go name Foo"),
    ("CMake Error: No CMAKE_CXX_COMPILER could be found.", "MinGW"),
    ("main.o:(.text+0x1a): undefined reference to `helper'", "add_executable"),
    ("fatal error: widget.h: No such file or directory", "include_directories"),
    ("ninja: error: 'main.cpp', needed by 'app.exe', missing and no known rule to make it", "Ninja"),
    ("error NETSDK1045: The current .NET SDK does not support targeting .NET 10.0", "net10.0"),
    ("Program.cs(4,9): error CS0103: The name 'Console2' does not exist in the current context", "Console2"),
    ("Program.cs(3,1): error CS0246: The type or namespace name 'List' could not be found", "using <Namespace>"),
    ("MSB4236: The SDK 'Microsoft.NET.Sdk' specified could not be found.", "global.json"),
    ("Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'express' imported from /app/index.js", "npm install express"),
    ("SyntaxError: Cannot use import statement outside a module", "\"type\": \"module\""),
    ("npm ERR! ERESOLVE unable to resolve dependency tree", "legacy-peer-deps"),
    ("Error: listen EADDRINUSE: address already in use :::3000", "3000"),
    ("error TS2307: Cannot find module 'lodash' or its corresponding type declarations.", "npm i lodash"),
    ("ReferenceError: window is not defined", "window"),
    ("error: externally-managed-environment\n× This environment is externally managed", "venv"),
    ("ModuleNotFoundError: No module named 'cv2'", "opencv-python"),
    ("ModuleNotFoundError: No module named 'requests'", "python -m pip install requests"),
    ("E   fixture 'tmp_db' not found", "conftest.py"),
    ("_tkinter.TclError: unknown option \"-colour\"", "Tk option -colour"),
    ("_tkinter.TclError: no display name and no $DISPLAY environment variable", "GUI display"),
    ("qt.qpa.plugin: Could not load the Qt platform plugin \"windows\"", "PySide6"),
    ("IndentationError: expected an indented block after 'if' statement on line 3", "Indent"),
    ("No matching distribution found for torch==9.9", "pip cannot find torch"),
    ("Get-Foo : The term 'Get-Foo' is not recognized as the name of a cmdlet", "not on PATH"),
    ("File C:\\x.ps1 cannot be loaded because running scripts is disabled on this system.", "ExecutionPolicy Bypass"),
    ("fatal: not a git repository (or any of the parent directories): .git", "git init"),
    ("Error: no such table: todos", "todos"),
    ("curl: (6) Could not resolve host: example.invalid", "DNS"),
    ("Unexpected output with no known pattern\nsomething broke: boom error here", "First error line"),
]


class ErrorsTest(unittest.TestCase):
    def test_kb_size(self):
        self.assertGreaterEqual(len(errors.KB), 100)

    def test_all_patterns_compile(self):
        import re
        for pat, _ in errors.KB:
            re.compile(pat)

    def test_cases(self):
        self.assertGreaterEqual(len(CASES), 40)
        for snippet, needle in CASES:
            with self.subTest(snippet=snippet[:60]):
                hs = errors.hints(snippet)
                joined = "\n".join(hs)
                self.assertTrue(hs, "no hints")
                self.assertLessEqual(len(hs), errors.MAX_HINTS)
                self.assertIn(needle, joined)

    def test_dedupe_and_cap(self):
        text = "\n".join(s for s, _ in CASES)
        hs = errors.hints(text)
        self.assertLessEqual(len(hs), 6)
        self.assertEqual(len(hs), len(set(hs)))

    def test_generic_fallback(self):
        hs = errors.hints("random noise\nerror: something odd happened")
        self.assertTrue(hs and "fix that line first" in hs[0])

    def test_empty_and_never_raises(self):
        self.assertEqual(errors.hints(""), [])
        self.assertEqual(errors.hints(None), [])


if __name__ == "__main__":
    unittest.main()
