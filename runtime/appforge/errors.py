"""Known-error knowledge base for appforge. hints(text) -> up to 6 concrete fixes.

Each KB entry: (regex, hint). Hints may use {1}, {2}... for regex groups.
Order = priority (most specific first). Stdlib only. Never raises.
Run: python -m unittest tests.test_errors -v
"""
from __future__ import annotations

import re

MAX_HINTS = 6
_FILE_LINE = re.compile(r"([A-Za-z]:[\\/][^\s:'\"()]+|[\w./\\-]+\.(?:kt|kts|java|py|rs|go|cpp|cc|c|h|hpp|cs|ts|tsx|js|xml|gradle|toml|cmake|txt))[:(](\d+)")
_ERR_LINE = re.compile(r"error|fail|exception|fatal|traceback", re.I)

KB: list[tuple[str, str]] = [
    # ================= Android: install (adb / PackageManager) =================
    (r"INSTALL_FAILED_UPDATE_INCOMPATIBLE", "Same package is signed with another key. Run: adb uninstall <applicationId> (or uninstall on the phone), then install again."),
    (r"INSTALL_FAILED_VERSION_DOWNGRADE", "versionCode is lower than the installed app. Raise versionCode in app/build.gradle.kts (defaultConfig) or uninstall the old app first."),
    (r"INSTALL_PARSE_FAILED_NO_CERTIFICATES", "APK is unsigned. Build with assembleDebug (auto-signed) or sign the release APK; never install app-release-unsigned.apk."),
    (r"INSTALL_PARSE_FAILED_MANIFEST_MALFORMED", "AndroidManifest.xml is broken XML. Open app/src/main/AndroidManifest.xml and fix the tag named in the log (unclosed tag or bad attribute)."),
    (r"INSTALL_FAILED_NO_MATCHING_ABIS", "APK has no native library for the phone CPU. Add abiFilters += listOf(\"arm64-v8a\") in defaultConfig, or drop the native .so."),
    (r"INSTALL_FAILED_INSUFFICIENT_STORAGE", "Phone storage is full. Free space on the phone, then retry the install."),
    (r"INSTALL_FAILED_VERIFICATION_FAILURE|INSTALL_FAILED_USER_RESTRICTED", "Play Protect or device policy blocked the install. Disable 'Scan apps with Play Protect' on the phone, or allow installs from this source."),
    (r"INSTALL_FAILED_OLDER_SDK", "Phone Android is older than minSdk. Lower minSdk in app/build.gradle.kts to the phone's API level or use a newer phone."),
    (r"INSTALL_FAILED_CONFLICTING_PROVIDER", "Another app declares the same ContentProvider authority. Change the authority in AndroidManifest.xml to com.appforge.<ident>.provider."),
    (r"INSTALL_FAILED_DEXOPT|INSTALL_FAILED_INVALID_APK", "APK is corrupt or truncated. Run appforge build again; delete app/build and rebuild."),
    (r"INSTALL_FAILED_TEST_ONLY", "APK was built as test-only. Use assembleDebug, not androidTest or testOnly builds."),
    (r"Failure \[INSTALL_FAILED", "Install rejected by the phone. Read the INSTALL_FAILED_* code in this line and apply that fix."),
    (r"adb: device unauthorized", "Phone has not accepted this PC. Unlock the phone, accept the 'Allow USB debugging' prompt (tick Always allow), then run: adb kill-server && adb devices."),
    (r"adb: no devices/emulators found|no devices/emulators found", "No phone connected. Plug USB, enable USB debugging, or run adb connect <ip>:5555. Check with: adb devices."),
    (r"device offline", "adb sees the phone but it is offline. Run: adb kill-server && adb start-server && adb devices; re-plug USB if still offline."),
    (r"Activity class \{[^}]*\} does not exist|Activity class .* does not exist", "Launch activity name in AndroidManifest.xml does not match a real class. Fix android:name on the <activity> to the full package path of the class."),
    (r"Failed to launch activity|Error type 3", "App installed but could not start. Check AndroidManifest.xml has a MAIN/LAUNCHER intent-filter on one activity; then read logcat FATAL EXCEPTION."),
    (r"FATAL EXCEPTION", "App crashed on start. Read the first 'Caused by' line and the 'at com.appforge...' frame; fix that file/line first."),
    (r"Didn't find class \"([^\"]+)\" on path", "Class {1} missing from the APK. Add the library in app/build.gradle.kts dependencies, or the class is in a module not packaged; rebuild with assembleDebug."),
    (r"java\.lang\.UnsatisfiedLinkError", "Native .so not packaged for this ABI. Add the ABI to abiFilters (arm64-v8a) and ship the .so under app/src/main/jniLibs/arm64-v8a/."),
    (r"ClassNotFoundException|NoClassDefFoundError", "A class is missing at runtime. Add the dependency that provides it to build.gradle.kts and rebuild (check the class name in the stack trace)."),
    (r"Failed to install the following Android SDK packages|Failed to install the following SDK components", "Android SDK package install failed. Run: sdkmanager --licenses (answer y), then sdkmanager --install \"platforms;android-36\" \"build-tools;36.0.0\"."),
    (r"License for package .* (was )?not accepted|You have not accepted the license", "Android SDK licenses not accepted. Run: sdkmanager --licenses and answer y to every prompt."),
    (r"Empty (APK|apk)|apk has no classes\.dex|no classes\.dex", "APK has no code. The app module is empty or build produced an empty APK; make sure MainActivity has setContent {} / real UI and rebuild."),

    # ================= Android / Gradle build =================
    (r"SDK location not found|sdk\.dir", "Android SDK path unknown. Create local.properties in the project root with: sdk.dir=C\\:\\\\Users\\\\Admin\\\\AppData\\\\Local\\\\Android\\\\Sdk (or the ANDROID_HOME path)."),
    (r"JAVA_HOME is set to an invalid directory", "JAVA_HOME points nowhere. Set JAVA_HOME to a real JDK folder containing bin\\java.exe (JDK 17 or 21), or clear it so Gradle uses the bundled JDK."),
    (r"Unsupported class file major version (\d+)", "Gradle/AGP is running on a JDK too old for the class files (major {1}). Use JDK 17+ (21 recommended): set org.gradle.java.home in gradle.properties."),
    (r"Could not determine java version from", "Java version check failed. Install JDK 21 and point JAVA_HOME at it; then rerun gradlew."),
    (r"Could not resolve all (files|dependencies) for configuration|Could not resolve com\.android|Could not resolve com\.google", "Dependency download failed (offline or bad version). Check the network; verify the version in gradle/libs.versions.toml exists on maven.google.com; then rerun: gradlew --refresh-dependencies."),
    (r"Plugin with id '([^']+)' not found|Plugin \[id: '([^']+)'\] was not found", "Gradle plugin {1}{2} not found. Add google() and mavenCentral() to pluginManagement.repositories in settings.gradle.kts and check the plugin version."),
    (r"This version of the Android Gradle plugin requires|requires Gradle (\d+(\.\d+)*)", "AGP needs a newer Gradle. Set distributionUrl in gradle/wrapper/gradle-wrapper.properties to the Gradle version the log names (Gradle 9.x for AGP 9)."),
    (r"Minimum supported Gradle version is", "Gradle wrapper is too old. Bump distributionUrl in gradle/wrapper/gradle-wrapper.properties to the required version."),
    (r"Namespace not specified", "Missing namespace. Add namespace = \"com.appforge.<ident>\" inside android { } in app/build.gradle.kts."),
    (r"Manifest merger failed", "Two manifests set the same attribute differently. Open the file named in the log and remove the duplicate, or add tools:replace=\"<attr>\" on that element."),
    (r"android:exported needs to be explicitly specified", "Android 12+ needs android:exported. Add android:exported=\"true\" to the activity (launcher) or \"false\" to other components in AndroidManifest.xml."),
    (r"error: package R does not exist", "R class not generated. Check the android namespace matches the package in the Kotlin/Java files, and that res/ XML is valid; run gradlew clean assembleDebug."),
    (r"AAPT: error: resource ([\w./:@]+) not found|resource ([\w./:@]+) not found", "Resource {1}{2} missing. Add it to app/src/main/res/values/strings.xml (or the matching values file), or fix the @string/ name typo."),
    (r"AAPT: error: attribute ([\w:]+) not found", "Attribute {1} unknown. Add xmlns:tools=\"http://schemas.android.com/tools\" to the root tag of that layout/manifest, or fix the attribute name."),
    (r"AAPT: error: .*invalid resource", "Invalid resource XML. Open the file in the log and fix the malformed tag or attribute value."),
    (r"Duplicate class kotlin\.", "kotlin-stdlib version clash. Make every Kotlin artifact use one version: set kotlin version once in libs.versions.toml and add constraints { implementation(\"org.jetbrains.kotlin:kotlin-stdlib:<version>\") }."),
    (r"Compose Compiler requires|is not compatible with Kotlin|requires Kotlin (\d[\d.]*)", "Kotlin/Compose versions do not match. Set the Compose compiler plugin (org.jetbrains.kotlin.plugin.compose) to the same Kotlin version in libs.versions.toml."),
    (r"Unresolved reference: (\w+)", "Kotlin cannot find '{1}'. Add the import (import <package>.{1}) or define it; check the file's package line and the dependency that provides it."),
    (r"Overload resolution ambiguity", "Two functions match the call. Give the arguments explicit names or cast one to the exact type."),
    (r"Type mismatch: inferred type is (\S+) but (\S+) was expected", "Kotlin got {1} but needs {2}. Convert it (.toInt(), .toString()) or change the declared type."),
    (r"Only safe \(\?\.\) or non-null asserted|Null can not be a value of a non-null type", "Nullable value used as non-null. Use ?. with ?: default, or check for null first."),
    (r"@Composable invocations can only happen from the context of a @Composable function", "A Compose function is called from normal code. Annotate the enclosing function with @Composable, or call it from inside setContent { }."),
    (r"Val cannot be reassigned", "Kotlin val cannot change. Change val to var for that variable."),
    (r"Expecting an element|Expecting '\}'|Expecting ','", "Kotlin syntax error. Check the braces and commas just before the line the log names."),
    (r"Execution failed for task ':[^']+:compile\w*Kotlin'", "Kotlin compile failed. Fix the first 'e: ' line in the log (file:line) before anything else."),
    (r"Execution failed for task ':[^']+:(\w+)'", "Gradle task {1} failed. Read the first line after 'What went wrong:' and fix that cause."),
    (r"Could not find method (\w+)\(\)", "Gradle DSL error: {1}() does not exist here. Put it inside the right block (dependencies {} / android {}) or fix the spelling."),
    (r"Build file '([^']+)' line: (\d+)", "Gradle script error in {1} at line {2}. Open that file at that line and fix the syntax."),
    (r"Cannot find a Java installation matching|No matching toolchains found", "Gradle toolchain JDK missing. Install JDK 21 and set org.gradle.java.home, or remove the toolchain {} block."),
    (r"Could not connect to a service", "Gradle cannot reach its daemon/network. Run gradlew --stop, then retry; check proxy settings in gradle.properties."),
    (r"Could not find com\.android\.tools", "AGP artifact missing. Check the AGP version in libs.versions.toml exists; add google() repository."),
    (r"ksp.*not compatible|KSP.*version", "KSP version does not match Kotlin. Use the KSP build for your exact Kotlin version."),

    # ================= Java / javac / JVM =================
    (r"error: cannot find symbol", "javac cannot find a name. Read the 'symbol:' line: add the import, define the variable/method, or fix the spelling at the file:line shown."),
    (r"error: package ([\w.]+) does not exist", "Package {1} missing. Add the import or put its jar on the classpath (javac -cp lib/*.jar ...)."),
    (r"error: class, interface, enum, or record expected", "Unbalanced braces. Count { and } above the reported line; a method or class closed too early."),
    (r"error: ';' expected", "Missing semicolon. Add ; at the end of the line before the reported position."),
    (r"error: incompatible types", "Type mismatch. Add an explicit cast like (int) or change the variable type to match."),
    (r"error: non-static (variable|method) .* cannot be referenced from a static context", "Static code uses an instance member. Make the member static, or create an object first (new Foo().bar())."),
    (r"error: unreported exception (\S+)", "Checked exception {1} not handled. Wrap the call in try/catch or add 'throws {1}' to the method signature."),
    (r"error: missing return statement", "Method can finish without returning. Add a return at the end or in every branch."),
    (r"error: class (\w+) is public, should be declared in a file named", "File name must match public class {1}. Rename the .java file to {1}.java."),
    (r"error: variable (\w+) might not have been initialized", "Variable {1} is read before it gets a value. Initialize it at declaration."),
    (r"error: (illegal start of expression|<identifier> expected|'\(' expected)", "Java syntax error at the reported line. Check the line above for a missing ) or } or stray character."),
    (r"Error: Could not find or load main class ([\w.]+)", "java cannot find class {1}. Compile first (javac -d out ...), then run from the same folder with -cp out {1}; check the package folder layout."),
    (r"error: no main method|Main method not found", "Class has no 'public static void main(String[] args)'. Add it to the class you run."),
    (r"release version (\d+) not supported", "javac is older than the requested target. Use the installed JDK version or change --release to an installed level."),
    (r"Exception in thread \"main\" java\.lang\.OutOfMemoryError", "Heap too small. Run with -Xmx2g or reduce the data size."),
    (r"Exception in thread \"main\" java\.lang\.NoClassDefFoundError", "A library class is missing from the classpath. Add its jar with -cp and rerun."),
    (r"java\.lang\.NullPointerException", "Null used. Read the top stack frame's file:line and add a null check or initialize the object."),
    (r"Exception in thread \"main\" java\.lang\.(\w+)", "Runtime {1} thrown. Fix the code at the first 'at <your package>' frame in the stack trace."),

    # ================= Rust / cargo =================
    (r"could not find .?Cargo\.toml", "No Cargo.toml here. cd into the crate folder (the one containing Cargo.toml), or create one: cargo new <name>."),
    (r"error\[E0425\]", "Rust name not found. Define the variable/function or add its 'use' path; check spelling."),
    (r"error\[E0433\]: failed to resolve", "Rust path not resolved. Add 'use' for the module, or add the crate to [dependencies] in Cargo.toml."),
    (r"error\[E0432\]: unresolved import", "Rust import path wrong. Fix the use line, or add the crate under [dependencies] in Cargo.toml and run cargo build."),
    (r"error\[E0599\]: no method named", "Method missing or trait not in scope. Add 'use <crate>::<Trait>;' at the top of the file."),
    (r"error\[E0277\]", "Trait bound not satisfied. Derive or implement the trait (e.g. #[derive(Debug, Clone)]) on the type named in the error."),
    (r"error\[E0382\]|use of moved value|borrow of moved value", "Value moved then reused. Call .clone() before the move, or borrow with & instead."),
    (r"error\[E0499\]|error\[E0502\]|cannot borrow .* as mutable", "Borrow conflict. Shorten the first borrow's scope (put it in {}), or clone the value."),
    (r"error\[E0308\]: mismatched types", "Rust type mismatch. Convert the value (as, into(), parse()) or change the declared type."),
    (r"error\[E0106\]: missing lifetime specifier", "Function returns a reference without a lifetime. Add <'a> to the fn and to the arguments/return: fn f<'a>(x: &'a str) -> &'a str."),
    (r"error: no bin target named|no targets specified", "No binary target. Add src/main.rs or a [[bin]] entry in Cargo.toml."),
    (r"no matching package named `([^`]+)` found", "Crate {1} not found on crates.io. Check the spelling in Cargo.toml and that the version exists."),
    (r"linker `([^`]+)` not found|error: linker .*not found", "Rust linker {1} missing. Use the GNU toolchain: rustup default stable-x86_64-pc-windows-gnu and put the MinGW bin folder on PATH."),
    (r"toolchain '([^']+)' is not installed", "Rust toolchain {1} missing. Run: rustup toolchain install stable-x86_64-pc-windows-gnu and rustup default stable-x86_64-pc-windows-gnu."),
    (r"error: failed to run custom build command", "A build.rs script failed. Read the 'stderr' lines under it; usually a missing C library or tool on PATH."),

    # ================= Go =================
    (r"undefined: (\w+)", "Go name {1} undefined. Declare it, or import the package that defines it; check capitalization (exported names start with uppercase)."),
    (r"\"([^\"]+)\" imported and not used", "Unused import {1}. Delete that import line, or use it."),
    (r"declared and not used: (\w+)", "Variable {1} unused. Use it or rename it to _ ."),
    (r"no required module provides package ([^;\s]+)", "Go module for {1} missing. Run: go get {1} then go mod tidy."),
    (r"go: go\.mod file not found", "No go.mod. Run: go mod init <modulename> in the project folder."),
    (r"missing go\.sum entry", "go.sum out of date. Run: go mod tidy."),
    (r"cannot find package \"([^\"]+)\"", "Package {1} not found. Run go mod tidy, or fix the import path."),

    # ================= C / C++ / MinGW / CMake / Ninja =================
    (r"undefined reference to [`'\"]?([^'`\"\s]+)", "Linker cannot find {1}. Add the .cpp that defines it to add_executable(...) in CMakeLists.txt, or link the library with target_link_libraries."),
    (r"multiple definition of [`'\"]?([^'`\"\s]+)", "{1} defined in two .cpp files. Move the definition into one .cpp and leave a declaration in the header; or mark inline."),
    (r"collect2: error: ld returned \d+ exit status", "Link failed. Read the 'undefined reference' or 'multiple definition' line above it."),
    (r"fatal error: ([\w./-]+\.h(pp)?): No such file or directory", "Header {1} not found. Add its folder with include_directories(...) in CMakeLists.txt or -I<path>."),
    (r"CMake Error at .*Could not find", "CMake package not found. Install it, or set -DCMAKE_PREFIX_PATH=<install dir> and rerun cmake."),
    (r"does not appear to contain CMakeLists\.txt", "Wrong folder for cmake. Run cmake from the folder that holds CMakeLists.txt, or pass its path as the source argument."),
    (r"No CMAKE_CXX_COMPILER could be found|CMAKE_C_COMPILER not set|No CMAKE_C_COMPILER could be found", "No compiler for CMake. Install MinGW-w64 (winget install -e --id MSYS2.MSYS2, then pacman -S mingw-w64-ucrt-x86_64-gcc), add its mingw64\\bin folder to PATH, delete the build folder and rerun cmake -G Ninja."),
    (r"ninja: error: .*missing and no known rule", "Ninja missing a file. Delete the build folder and rerun cmake; check the source path in CMakeLists.txt."),
    (r"CMake Error: .*No SOURCES given", "add_executable has no sources. Add the .cpp files to add_executable(<name> main.cpp)."),
    (r"'([\w:]+)' has not been declared|is not a member of 'std'|was not declared in this scope", "{1} is not declared. Add the matching #include (e.g. <vector>, <string>, <iostream>) at the top of the file."),
    (r"error: expected ';' before", "C/C++ missing ; before the named token. Add it at the end of the previous statement."),
    (r"gcc: fatal error: no input files", "Compiler got no sources. Pass the .c/.cpp files on the command line or add them to CMakeLists.txt."),
    (r"invalid conversion from", "C/C++ type conversion invalid. Cast explicitly (static_cast<T>(x)) or fix the type."),

    # ================= .NET =================
    (r"NETSDK1045", "Target framework not supported by installed SDK. Install the .NET 10 SDK (winget install Microsoft.DotNet.SDK.10) and set <TargetFramework>net10.0</TargetFramework>."),
    (r"NETSDK1004|Assets file .* not found", "Restore missing. Run: dotnet restore in the project folder, then dotnet build."),
    (r"MSB4236", "MSBuild SDK not found. Remove or fix global.json (set the version to an installed SDK) and rerun dotnet build."),
    (r"error CS0246: The type or namespace name '([^']+)'", "Type {1} not found. Add 'using <Namespace>;' or the NuGet PackageReference that provides it."),
    (r"error CS0103: The name '([^']+)' does not exist", "Name {1} unknown. Declare it or add its using/namespace; check the spelling."),
    (r"error CS1002|error CS1513", "C# missing ; or }. Check the line before the reported position."),
    (r"error CS0029|error CS1503", "C# type mismatch. Cast or convert the value to the expected type."),
    (r"error CS0161", "Not all code paths return a value. Add a return at the end of the method."),
    (r"error CS8602", "Possible null dereference. Add a null check or use ?. before the member."),
    (r"error NU1101|error NU1102|error NU1605", "NuGet package not found or version wrong. Check the package name and version on nuget.org and fix PackageReference in the .csproj."),
    (r"error CS5001", "Project has no entry point. Add a Program.cs with static void Main or top-level statements."),
    (r"Could not load file or assembly '([^']+)'", "Assembly {1} missing at runtime. Add its PackageReference and rebuild; copy it next to the .exe."),

    # ================= Node / npm / TS / JS =================
    (r"ERR_MODULE_NOT_FOUND.*Cannot find (module|package) '([^']+)'", "Node cannot find {2}. Run: npm install {2}; in ESM imports add the full file path with .js extension."),
    (r"Cannot use import statement outside a module", "File uses import but Node thinks CommonJS. Add \"type\": \"module\" to package.json, or rename the file to .mjs."),
    (r"Cannot find module '([^']+)'", "Module {1} missing. Run npm install {1} in the project folder; for local files check the relative path."),
    (r"ERESOLVE unable to resolve dependency tree", "npm peer conflict. Run: npm install --legacy-peer-deps, or align the versions named in the log."),
    (r"npm ERR! code E404|404 Not Found.*registry", "npm package name wrong or not on the registry. Check spelling on npmjs.com."),
    (r"npm ERR! missing script: (\S+)", "package.json has no script {1}. Add it under \"scripts\" or run the correct script name."),
    (r"EADDRINUSE.*:(\d+)", "Port {1} is busy. Find and stop the owner: netstat -ano | findstr :{1}, then taskkill /PID <pid> /F; or use another port."),
    (r"Address already in use", "Port already in use. Run: netstat -ano | findstr :<port> and stop that PID, or change the port."),
    (r"TS2307: Cannot find module '([^']+)'", "TypeScript cannot find {1}. Install it (npm i {1}) or its types (npm i -D @types/{1})."),
    (r"TS2304: Cannot find name '([^']+)'", "TypeScript name {1} unknown. Import it or declare it."),
    (r"TS2339: Property '([^']+)' does not exist", "Property {1} not in the type. Add it to the interface/type or fix the spelling."),
    (r"TS2322: Type", "TypeScript type mismatch on the reported line. Fix the value or widen the declared type."),
    (r"TS7006: Parameter '([^']+)' implicitly has an 'any' type", "Parameter {1} needs a type. Annotate it, e.g. (x: number)."),
    (r"Failed to resolve import \"([^\"]+)\"", "Vite cannot resolve {1}. Run npm install and check the import path/case."),
    (r"ReferenceError: (\w+) is not defined", "JavaScript {1} not defined. Declare it (const/let), import it, or fix the name; check the file it is in."),
    (r"SyntaxError: Unexpected token", "JavaScript syntax error. Open the file at the line in the stack and check brackets, quotes and commas."),
    (r"EACCES: permission denied", "No permission for that path. Use a folder you own (not Program Files) or run the terminal as admin for that step."),
    (r"ENOSPC", "Disk full. Free space on the drive, then retry."),
    (r"ENOENT: no such file or directory", "File or folder path wrong. Use an absolute path, and check the file exists (dir or Get-ChildItem)."),

    # ================= Python =================
    (r"externally-managed-environment", "System Python blocks pip (PEP 668). Use a venv: python -m venv .venv then .venv\\Scripts\\python -m pip install <pkg>; or uv venv + uv pip install."),
    (r"No module named ['\"]?cv2", "Module cv2 comes from the opencv-python package: pip install opencv-python in the venv."),
    (r"No module named ['\"]?PIL", "PIL comes from pillow: pip install pillow."),
    (r"No module named ['\"]?yaml", "yaml comes from pyyaml: pip install pyyaml."),
    (r"No module named ['\"]?bs4", "bs4 comes from beautifulsoup4: pip install beautifulsoup4."),
    (r"No module named ['\"]?tkinter|No module named '_tkinter'", "Python lacks tkinter. Reinstall Python from python.org with 'tcl/tk and IDLE' ticked, or: winget install -e --id Python.Python.3.13."),
    (r"No module named ['\"]?([\w.]+)", "Python module {1} missing. Install it into the same interpreter: python -m pip install {1} (use the venv python)."),
    (r"fixture '([^']+)' not found", "pytest fixture {1} missing. Define it with @pytest.fixture in tests/conftest.py or in the test file."),
    (r"ImportError: cannot import name '([^']+)'", "Name {1} not in that module. Check the module version or the spelling of the import."),
    (r"IndentationError: expected an indented block", "Python block has no body. Indent the line after the colon (4 spaces)."),
    (r"IndentationError|TabError", "Python indentation broken. Use 4 spaces only; no mixed tabs."),
    (r"SyntaxError: invalid syntax", "Python syntax error at the reported line: check missing colon, parenthesis or quote on that or the line above."),
    (r"TclError: unknown option \"([^\"]+)\"", "Tk option {1} does not exist for that widget. Remove it or use the correct option name."),
    (r"_tkinter\.TclError: no display name|couldn't connect to display", "No GUI display for tkinter here. Run the GUI on the desktop session, not a service/SSH session; tests should not open windows."),
    (r"TclError", "Tkinter error. Read the message; usually a bad option, widget name or a window closed twice."),
    (r"could not load the Qt platform plugin", "PySide6 platform plugin missing. Run: python -m pip install PySide6 in the venv; set QT_QPA_PLATFORM=windows."),
    (r"No available video device", "pygame has no display. Run on the desktop session; for tests set SDL_VIDEODRIVER=dummy before importing pygame."),
    (r"No matching distribution found for ([\w.-]+)", "pip cannot find {1} for this Python/OS. Check the version exists for Python 3.13 on pypi.org, or install from a wheel."),
    (r"pip's dependency resolver does not currently take into account", "Installed packages conflict. Use a fresh venv and install only the needed packages with pinned versions."),
    (r"FileNotFoundError: \[Errno 2\] No such file or directory: '([^']+)'", "File {1} not found. Use an absolute path, or cd to the project folder before running."),
    (r"PermissionError: \[Errno 13\]", "Python cannot write that path. Use a folder you own or close the program holding the file."),
    (r"ZeroDivisionError", "Division by zero. Check the divisor before dividing."),
    (r"KeyError: '([^']+)'", "Dict key {1} missing. Use .get('{1}') or check the key exists."),
    (r"AttributeError: '(\w+)' object has no attribute '([^']+)'", "{1} has no attribute {2}. Check the object type or spelling of {2}."),
    (r"TypeError: .* takes (\d+) positional argument", "Function called with wrong number of arguments. Match the signature (it takes {1})."),
    (r"AssertionError", "A test assertion failed. Read the expected vs actual values in the output; fix the code, not the expectation, unless the spec changed."),

    # ================= PowerShell / Windows shell =================
    (r"is not recognized as (the name of a cmdlet|an internal or external command)", "Command not installed or not on PATH. Install it (winget install -e --id <id>) or add its folder to PATH; reopen the terminal."),
    (r"cannot be loaded because running scripts is disabled", "PowerShell blocks scripts. Run: powershell -NoProfile -ExecutionPolicy Bypass -File <script.ps1>."),
    (r"ParserError.*Missing closing '\}'|Missing closing '\)'|Unexpected token '\}'|TerminatorExpectedAtEndOfString", "PowerShell brace/quote mismatch. Check the reported line and the one above; use single quotes for literal text."),
    (r"Unexpected token '&'", "Use & to call a path with spaces: & \"C:\\path with space\\tool.exe\" args."),
    (r"Error 1603", "MSI install error 1603. Run the installer as admin, close the app first, or uninstall the older version."),
    (r"The application to execute does not exist", "Exe path wrong. Check the exe name in the output folder (bin/Release/...) and the path in the launcher."),
    (r"No module named 'pywinauto'", "pywinauto missing. Install into the venv: python -m pip install pywinauto."),

    # ================= Network / git / misc =================
    (r"Could not resolve host", "DNS failed: no internet or wrong host. Check network; for offline builds use cached deps."),
    (r"SSL certificate problem", "TLS certificate rejected (proxy or old CA). Update the CA bundle or retry on a working network; do not disable verification."),
    (r"Connection refused|ECONNREFUSED", "Nothing listens on that port. Start the server first and check its port in the log."),
    (r"Only one usage of each socket address", "Port taken by another process. Stop it: netstat -ano | findstr :<port> and taskkill /PID <pid> /F."),
    (r"fatal: not a git repository", "No git repo here. Run git init in the project folder."),
    (r"CONFLICT \(content\)|Automatic merge failed", "Git merge conflict. Open the files with <<<<<<< markers, keep the right code, remove markers, git add, git commit."),
    (r"no such table: (\w+)", "SQLite table {1} missing. Run the schema/migration script first (create the table) or check the database path."),
    (r"no such column: (\w+)", "SQL column {1} missing. Fix the column name or add it in the schema/migration."),
    (r"database is locked", "SQLite file locked by another process. Close other connections/apps using the DB, then retry."),
    (r"No space left on device", "Disk full. Free space or delete build caches (build folders), then retry."),
    (r"Out of memory|MemoryError|OutOfMemory", "Out of memory. Reduce the data size, or raise the limit (e.g. -Xmx, or smaller batches)."),
    (r"Segmentation fault|Access violation|0xC0000005", "Native crash (bad pointer). Check array bounds and null pointers in the code named in the stack trace."),
    (r"Permission denied", "No permission. Use a path you own, or run the step as admin; do not change system folders."),
    (r"timed out", "Operation timed out. Check the service is running and the network is up; retry once with a longer timeout."),
    (r"command not found|: not found", "Shell command missing. Install the tool (winget/choco), or use the PowerShell equivalent."),
    (r"exit code 137|Killed", "Process killed (likely out of memory). Lower memory use or give it more RAM."),
    (r"ENOTFOUND", "Host name not found. Check the URL spelling and the network connection."),
    (r"401 Unauthorized|403 Forbidden", "HTTP auth refused. Check the token/credentials in env vars or config; do not paste secrets into logs."),
    (r"404 Not Found", "HTTP 404: URL path wrong. Check the endpoint path in the route/config."),
    (r"CERTIFICATE_VERIFY_FAILED", "Python cannot verify TLS. Use the system CA store (pip install certifi) or set the proxy CA; do not disable verification."),
]


def _fill(hint: str, m: re.Match) -> str:
    out = hint
    for i, g in enumerate(m.groups(), 1):
        out = out.replace("{%d}" % i, g or "")
    return out


def _generic(text: str) -> list[str]:
    for line in text.splitlines():
        if _ERR_LINE.search(line) and line.strip():
            return ["First error line: " + line.strip()[:300] + " -> fix that line first"]
    return []


def hints(text: str) -> list[str]:
    """Return up to 6 concrete fixes for the given error text. Never raises."""
    try:
        if not text:
            return []
        out: list[str] = []

        def add(h: str):
            if h and h not in out and len(out) < MAX_HINTS:
                out.append(h)

        for pat, hint in KB:
            try:
                m = re.search(pat, text, re.I | re.M)
            except re.error:
                continue
            if m:
                add(_fill(hint, m))
                if len(out) >= MAX_HINTS:
                    break
        if not out:
            for h in _generic(text):
                add(h)
        else:
            fl = _FILE_LINE.search(text)
            if fl:
                add(f"Open {fl.group(1)} at line {fl.group(2)} and fix it.")
        return out
    except Exception:  # noqa: BLE001
        return []


if __name__ == "__main__":
    import sys
    data = sys.stdin.read() if len(sys.argv) < 2 or sys.argv[1] == "-" else open(sys.argv[1], encoding="utf-8", errors="replace").read()
    print("\n".join("HINT: " + h for h in hints(data)) or "no known error pattern found")
