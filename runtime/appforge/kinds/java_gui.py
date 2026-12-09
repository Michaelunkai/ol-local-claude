"""appforge kind `java-gui`: Swing desktop app in plain JDK 17 (javac + jar, no Gradle/Maven, no FlatLaf).

smoke()/post_install() use a GENERIC probe (AfProbe, compiled into a temp dir, never into the project)
that works for ANY Swing app: it starts the app's main(), walks the visible windows, dumps their
texts and writes a screenshot. Every function returns Result and never raises.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from common import (Result, run, tool_env, substitute_tree, names, TEMPLATES, evidence_dir,
                    count_tests_in_output, tail, JAVA_HOME, ROOT)

KIND = "java-gui"
DESCRIPTION = "Desktop app in Java 17 Swing (javac + jar, no Gradle/Maven), file storage in %APPDATA%, generic Swing UI probe"
LANGUAGES = ["java"]
GUIDE = """java-gui playbook (Java 17 Swing, plain JDK, no Gradle/Maven, no FlatLaf):
Layout: src/main/java/<pkg>/Main.java = window + wiring only (JFrame, JMenuBar, JTabbedPane, JList,
  JTextField, JButton, JLabel). src/main/java/<pkg>/Store.java = rules + JSON file (NO Swing in Store).
  src/test/java/<pkg>/StoreTest.java = self-run tests (each static method named test* is one test).
Add a button: (1) JButton b = new JButton("Export") with a real label, (2) addActionListener that calls
  Store, (3) add it to a panel in Main, (4) add testX in StoreTest, (5) DEMANDS line:
  - [ ] Export works | ui: "Export"
Every user demand must be VISIBLE TEXT: JLabel text, JButton text, JMenuItem text, JTabbedPane title,
  list item. appforge reads the real visible texts of the running window (the title alone is not enough).
A window needs >=2 content widgets (labels, buttons, fields, list items, tab titles) or it counts as EMPTY.
Swing rules: build the UI inside SwingUtilities.invokeLater (main does). Never block the event thread
  with Thread.sleep or long file IO. No modal JOptionPane at startup (smoke would hang): show status text.
Build errors look like File.java:LINE: error: MESSAGE. Open that file at that line, fix it, verify again.
Never leave placeholder text (TODO, Lorem, Hello World, not implemented) in the code.
Data file: APP_DATA_DIR env var if set, else %APPDATA%/<slug>/tasks.json. Smoke uses a temp dir.
Only javac and jar are used. Do not add Gradle, Maven, FlatLaf or jars.
FINISH: appforge verify <dir> until PASS, then appforge install <dir>."""

PLACEHOLDER_PATTERNS = [
    (r"Hello World", 0),
    (r"\bTODO\b", 0),
    (r"Lorem", 0),
    (r"not implemented", re.IGNORECASE),
]
_SWING_RX = re.compile(r"^\s*import\s+javax\.swing", re.M)
_SKIP = {".git", ".gradle", "build", "target", "node_modules", "bin", "obj", "dist", "__pycache__",
         ".appforge", "out", ".idea", ".vs"}
PROBE_WAIT_S = 2          # app main() gets this long before the probe reads windows (written into AfProbe)
PROBE_TIMEOUT_S = 60      # hard limit for one probe run (kills hung apps and modal dialogs)
CREATE_NO_WINDOW = 0x08000000

# Generic probe. Kept as text so it lives only inside this kind, compiled into a temp dir at run time.
PROBE_SRC = r'''import java.awt.Component;
import java.awt.Container;
import java.awt.Dialog;
import java.awt.Frame;
import java.awt.Rectangle;
import java.awt.Robot;
import java.awt.Window;
import java.awt.image.BufferedImage;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import javax.imageio.ImageIO;
import javax.swing.AbstractButton;
import javax.swing.JFrame;
import javax.swing.JLabel;
import javax.swing.JList;
import javax.swing.JMenu;
import javax.swing.JMenuBar;
import javax.swing.JMenuItem;
import javax.swing.JTabbedPane;
import javax.swing.JTable;
import javax.swing.SwingUtilities;
import javax.swing.text.JTextComponent;

/** appforge generic Swing probe. Usage: java -cp probeDir;app.jar AfProbe MainClass outJson */
public final class AfProbe {
    private static final List<String[]> ITEMS = new ArrayList<>();
    private static volatile String appError = "";

    private AfProbe() {
    }

    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.err.println("usage: AfProbe <MainClass> <outJson>");
            System.exit(2);
        }
        String mainClass = args[0];
        Path out = Paths.get(args[1]).toAbsolutePath();
        Path dir = out.getParent();
        Files.createDirectories(dir);

        Thread app = new Thread(() -> runApp(mainClass), "app-main");
        app.setDaemon(true);
        app.start();
        Thread.sleep(__WAIT_MS__);

        int[] windows = {0};
        String[] shot = {""};
        String[] shotErr = {""};
        SwingUtilities.invokeAndWait(() -> {
            boolean shotDone = false;
            for (Window w : Window.getWindows()) {
                if (!w.isShowing()) {
                    continue;
                }
                windows[0]++;
                if (w instanceof Frame f) {
                    add("window", f.getTitle());
                } else if (w instanceof Dialog d) {
                    add("window", d.getTitle());
                }
                if (w instanceof JFrame jf && jf.getJMenuBar() != null) {
                    walk(jf.getJMenuBar());
                }
                walk(w);
                if (!shotDone && w.getWidth() > 0) {
                    shotDone = true;
                    try {
                        Rectangle r = w.getBounds();
                        BufferedImage img = new Robot().createScreenCapture(r);
                        Path png = dir.resolve("screenshot.png");
                        ImageIO.write(img, "png", png.toFile());
                        shot[0] = png.toString();
                    } catch (Throwable t) {
                        shotErr[0] = t.toString();
                    }
                }
            }
        });

        StringBuilder sb = new StringBuilder("{\n");
        sb.append("  \"windows\": ").append(windows[0]).append(",\n");
        sb.append("  \"appError\": ").append(quote(appError)).append(",\n");
        sb.append("  \"screenshot\": ").append(quote(shot[0])).append(",\n");
        sb.append("  \"screenshotError\": ").append(quote(shotErr[0])).append(",\n");
        sb.append("  \"items\": [\n");
        for (int i = 0; i < ITEMS.size(); i++) {
            sb.append("    {\"kind\": ").append(quote(ITEMS.get(i)[0]))
              .append(", \"text\": ").append(quote(ITEMS.get(i)[1])).append("}");
            sb.append(i + 1 < ITEMS.size() ? ",\n" : "\n");
        }
        sb.append("  ]\n}\n");
        Files.writeString(out, sb.toString(), StandardCharsets.UTF_8);
        System.out.println("[AfProbe] windows=" + windows[0] + " items=" + ITEMS.size());
        System.exit(0);
    }

    private static void runApp(String mainClass) {
        try {
            Method m = Class.forName(mainClass).getMethod("main", String[].class);
            m.invoke(null, (Object) new String[0]);
        } catch (InvocationTargetException e) {
            appError = String.valueOf(e.getCause());
            e.getCause().printStackTrace();
        } catch (Throwable t) {
            appError = t.toString();
            t.printStackTrace();
        }
    }

    private static void add(String kind, String text) {
        if (text == null) {
            return;
        }
        String t = text.replaceAll("<[^>]+>", " ").replaceAll("\\s+", " ").trim();
        if (!t.isEmpty()) {
            ITEMS.add(new String[] {kind, t});
        }
    }

    private static void walk(Component c) {
        if (c == null || !c.isVisible()) {
            return;
        }
        if (c instanceof JMenuBar bar) {
            for (int i = 0; i < bar.getMenuCount(); i++) {
                walk(bar.getMenu(i));
            }
            return;
        }
        if (c instanceof JMenu menu) {
            add("menu", menu.getText());
            for (Component sub : menu.getMenuComponents()) {
                if (sub instanceof JMenuItem mi) {
                    add("menu", mi.getText());
                }
            }
            return;
        }
        if (c instanceof JMenuItem item) {
            add("menu", item.getText());
            return;
        }
        if (c instanceof AbstractButton b) {
            add("button", b.getText());
            return;
        }
        if (c instanceof JLabel label) {
            add("label", label.getText());
            return;
        }
        if (c instanceof JTextComponent field) {
            add("field", field.getText());
            return;
        }
        if (c instanceof JList<?> list) {
            for (int i = 0; i < list.getModel().getSize(); i++) {
                add("item", String.valueOf(list.getModel().getElementAt(i)));
            }
            return;
        }
        if (c instanceof JTable table) {
            for (int col = 0; col < table.getColumnCount(); col++) {
                add("header", table.getColumnName(col));
            }
            for (int r = 0; r < table.getRowCount(); r++) {
                for (int col = 0; col < table.getColumnCount(); col++) {
                    add("cell", String.valueOf(table.getValueAt(r, col)));
                }
            }
            return;
        }
        if (c instanceof JTabbedPane tabs) {
            for (int i = 0; i < tabs.getTabCount(); i++) {
                add("tab", tabs.getTitleAt(i));
            }
        }
        if (c instanceof Container box) {
            for (Component child : box.getComponents()) {
                walk(child);
            }
        }
    }

    private static String quote(String s) {
        StringBuilder sb = new StringBuilder("\"");
        for (char ch : (s == null ? "" : s).toCharArray()) {
            switch (ch) {
                case '"' -> sb.append("\\\"");
                case '\\' -> sb.append("\\\\");
                case '\n' -> sb.append("\\n");
                case '\r' -> sb.append("\\r");
                case '\t' -> sb.append("\\t");
                default -> {
                    if (ch < 0x20) {
                        sb.append(String.format("\\u%04x", (int) ch));
                    } else {
                        sb.append(ch);
                    }
                }
            }
        }
        return sb.append('"').toString();
    }
}
'''.replace("__WAIT_MS__", str(PROBE_WAIT_S * 1000))


def _java(tool: str) -> str:
    p = Path(JAVA_HOME) / "bin" / (tool + ".exe")
    return str(p) if p.exists() else tool


def _meta(d: Path) -> dict:
    try:
        return json.loads((Path(d) / ".appforge.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _app_name(d: Path) -> str:
    return _meta(d).get("name") or Path(d).name


def _slug(d: Path) -> str:
    return names(_app_name(Path(d)))["__APP_SLUG__"]


def _sources(d: Path, which: str) -> list[Path]:
    base = Path(d) / "src" / which / "java"
    return sorted(base.rglob("*.java")) if base.is_dir() else []


def _pkg_of(d: Path, which: str, f: Path) -> str:
    rel = f.relative_to(Path(d) / "src" / which / "java")
    return ".".join(rel.parent.parts)


def _main_class(d: Path) -> str | None:
    for f in _sources(d, "main"):
        if f.name == "Main.java":
            pkg = _pkg_of(d, "main", f)
            return f"{pkg}.Main" if pkg else "Main"
    return None


def _jar_path(d: Path, build_res=None) -> Path:
    if build_res is not None:
        for a in getattr(build_res, "artifacts", None) or []:
            if str(a).endswith(".jar"):
                return Path(a)
    return Path(d) / "build" / f"{_slug(Path(d))}.jar"


def _javac(d: Path, srcs: list[Path], out: Path, cp: str | None = None) -> tuple[int, str]:
    out.mkdir(parents=True, exist_ok=True)
    argf = out.parent / f"argfile-{out.name}.txt"
    argf.write_text("\n".join('"' + p.relative_to(d).as_posix() + '"' for p in srcs), encoding="utf-8")
    cmd = [_java("javac"), "-encoding", "UTF-8", "-d", out.relative_to(d).as_posix()]
    if cp:
        cmd += ["-cp", cp]
    cmd.append("@" + argf.relative_to(d).as_posix())
    return run(cmd, cwd=d, timeout=300)


def _win_install():
    try:
        import win_install  # appforge puts its root on sys.path
        return win_install
    except Exception:  # noqa: BLE001
        return None


def detect(d: Path) -> int:
    d = Path(d)
    src = d / "src"
    if not src.is_dir() or (src / "main" / "AndroidManifest.xml").exists():
        return 0
    for f in src.rglob("*.java"):
        if any(p in _SKIP for p in f.relative_to(d).parts[:-1]):
            continue
        try:
            txt = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if _SWING_RX.search(txt):
            return 75
    return 0


def scaffold(name: str, d: Path, opts: dict | None = None) -> Result:
    try:
        files = substitute_tree(TEMPLATES / KIND, Path(d), names(name))
        if not files:
            return Result(False, summary="template java-gui is empty or missing")
        return Result(True, summary=f"scaffolded {len(files)} files for {names(name)['__APP_NAME__']}",
                      artifacts=files)
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"scaffold failed: {e!r}")


def build(d: Path, opts: dict | None = None) -> Result:
    try:
        d = Path(d)
        srcs = _sources(d, "main")
        if not srcs:
            return Result(False, summary="no Java sources under src/main/java")
        mainc = _main_class(d)
        if not mainc:
            return Result(False, summary="no Main.java under src/main/java; the jar needs a main class")
        slug = _slug(d)
        if (d / "build").exists():
            shutil.rmtree(d / "build", ignore_errors=True)
        rc, log = _javac(d, srcs, d / "build" / "classes")
        if rc != 0:
            errors = [ln for ln in log.splitlines() if ": error:" in ln]
            first = errors[0] if errors else "see log"
            return Result(False, summary=f"javac failed with {len(errors)} error(s). First: {first}. "
                                         "Open that file at that line, fix it, then run verify again.",
                          log=tail(log))
        jar = d / "build" / f"{slug}.jar"
        rc2, log2 = run([_java("jar"), "--create", "--file", f"build/{slug}.jar",
                         "--main-class", mainc, "-C", "build/classes", "."], cwd=d, timeout=120)
        if rc2 != 0 or not jar.exists():
            return Result(False, summary="jar packaging failed", log=tail(log + log2))
        return Result(True, summary=f"built build/{slug}.jar ({jar.stat().st_size} bytes) from {len(srcs)} sources",
                      log=tail(log + log2), artifacts=[jar])
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"build crashed: {e!r}")


def test(d: Path, opts: dict | None = None) -> Result:
    try:
        d = Path(d)
        tests = _sources(d, "test")
        if not tests:
            return Result(False, summary="no test sources under src/test/java; add StoreTest-style tests",
                          details={"tests": 0})
        if not (d / "build" / "classes").is_dir():
            return Result(False, summary="build/classes missing; run build first", details={"tests": 0})
        tc = d / "build" / "test-classes"
        rc, log = _javac(d, tests, tc, cp="build/classes")
        if rc != 0:
            return Result(False, summary="test compile failed", log=tail(log), details={"tests": 0})
        cp = "build" + os.sep + "classes" + os.pathsep + "build" + os.sep + "test-classes"
        total, out_all, failed = 0, [], []
        for f in tests:
            if not f.name.endswith("Test.java"):
                continue
            pkg = _pkg_of(d, "test", f)
            fqn = (pkg + "." if pkg else "") + f.stem
            rc, out = run([_java("java"), "-cp", cp, fqn], cwd=d, timeout=300)
            out_all.append(f"$ java {fqn} (rc {rc})\n{out}")
            total += count_tests_in_output(out)
            if rc != 0:
                failed.append(fqn)
        log = "\n".join(out_all)
        if failed:
            return Result(False, summary=f"tests failed in: {', '.join(failed)}. Read the FAILED lines above.",
                          log=tail(log), details={"tests": total})
        if total == 0:
            return Result(False, summary="0 tests ran; the test runner must print 'N passed, 0 failed'",
                          log=tail(log), details={"tests": 0})
        return Result(True, summary=f"{total} passed, 0 failed", log=tail(log), details={"tests": total})
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"test crashed: {e!r}", details={"tests": 0})


def _compile_probe(tmp: Path) -> tuple[Path | None, str]:
    src_dir = tmp / "probe-src"
    src_dir.mkdir(parents=True, exist_ok=True)
    src = src_dir / "AfProbe.java"
    src.write_text(PROBE_SRC, encoding="utf-8")
    out = tmp / "probe-classes"
    out.mkdir(parents=True, exist_ok=True)
    rc, log = run([_java("javac"), "-encoding", "UTF-8", "-d", str(out), str(src)], cwd=tmp, timeout=120)
    if rc != 0 or not (out / "AfProbe.class").exists():
        return None, tail(log)
    return out, ""


def _run_probe(main_class: str, jar: Path, out_dir: Path, tmp: Path, probe_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "probe.json"
    out_json.unlink(missing_ok=True)
    shot = out_dir / "screenshot.png"
    shot.unlink(missing_ok=True)
    data_dir = tmp / "appdata"
    data_dir.mkdir(parents=True, exist_ok=True)
    env = tool_env({"APP_DATA_DIR": str(data_dir)})
    cmd = [_java("java"), "-cp", f"{probe_dir}{os.pathsep}{jar}", "AfProbe", main_class, str(out_json)]
    out_f, err_f = out_dir / "probe-stdout.txt", out_dir / "probe-stderr.txt"
    timed_out, rc = False, None
    with open(out_f, "w", encoding="utf-8", errors="replace") as fo, \
            open(err_f, "w", encoding="utf-8", errors="replace") as fe:
        try:
            p = subprocess.Popen(cmd, cwd=str(out_dir), stdin=subprocess.DEVNULL, stdout=fo, stderr=fe,
                                 env=env, creationflags=CREATE_NO_WINDOW)
        except OSError as e:
            return {"data": None, "rc": 127, "stderr": f"could not start java: {e!r}", "timed_out": False,
                    "shot": ""}
        try:
            rc = p.wait(timeout=PROBE_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            timed_out = True
            p.kill()
            rc = p.wait()
    stderr = err_f.read_text(encoding="utf-8", errors="replace") if err_f.exists() else ""
    data = None
    if out_json.exists():
        try:
            data = json.loads(out_json.read_text(encoding="utf-8"))
        except ValueError:
            data = None
    return {"data": data, "rc": rc, "stderr": stderr, "timed_out": timed_out,
            "shot": str(shot) if shot.exists() else ""}


def _judge(label: str, res: dict) -> Result:
    data, rc, stderr = res["data"], res["rc"], res["stderr"]
    det = {"stdout": "", "texts": [], "screenshot": res["shot"], "window_via": "swing-probe", "rc": rc}
    if res["timed_out"]:
        return Result(False, f"{label}: no exit within {PROBE_TIMEOUT_S}s (hang, or a modal dialog at "
                             "startup). Remove blocking dialogs from startup, then verify again.",
                      tail(stderr, 3000), details=det)
    if data is None:
        return Result(False, f"{label}: app crashed before the probe could read its window (exit {rc}). "
                             "Read the exception in the log and fix it.", tail(stderr, 4000), details=det)
    items = [(str(i.get("kind", "")), str(i.get("text", ""))) for i in data.get("items", [])]
    texts = [t for _, t in items]
    det.update({"texts": texts, "items": items, "windows": data.get("windows", 0),
                "screenshot_error": data.get("screenshotError", "")})
    app_error = data.get("appError", "")
    if app_error or "Exception in thread" in stderr:
        return Result(False, f"{label}: the app threw an exception ({(app_error or 'see stderr')[:200]}). "
                             "Fix it, then verify again.", tail(stderr, 4000), details=det)
    if data.get("windows", 0) == 0:
        return Result(False, f"{label}: no window was shown within {PROBE_WAIT_S} s. Create a JFrame "
                             "and call setVisible(true) in Main.", tail(stderr, 3000), details=det)
    body = [t for k, t in items if k not in ("window", "menu")]
    if not body:
        return Result(False, f"{label}: window is EMPTY (only its title or menu). Add labels, buttons, "
                             "a list or tabs with real text.", tail(stderr, 3000), details=det)
    if len(body) < 2:
        return Result(False, f"{label}: window shows only {len(body)} content widget(s); a real app needs "
                             "at least 2.", tail(stderr, 3000), details=det)
    msg = f"{label}: window up, {data.get('windows')} window(s), {len(body)} content widgets"
    if data.get("screenshotError"):
        msg += f" (screenshot skipped: {str(data['screenshotError'])[:120]})"
    return Result(True, msg, tail(stderr, 3000), artifacts=[res["shot"]] if res["shot"] else [], details=det)


def smoke(d: Path, opts: dict | None, build_res: Result) -> Result:
    tmp = None
    try:
        d = Path(d)
        jar = _jar_path(d, build_res)
        if not jar.exists():
            return Result(False, summary="jar missing; run build first")
        mainc = _main_class(d)
        if not mainc:
            return Result(False, summary="no Main class found under src/main/java")
        tmp = Path(tempfile.mkdtemp(prefix="appforge-jgui-"))
        probe_dir, perr = _compile_probe(tmp)
        if probe_dir is None:
            return Result(False, summary="could not compile the generic Swing probe (appforge bug)", log=perr)
        res = _run_probe(mainc, jar, evidence_dir(d) / "smoke", tmp, probe_dir)
        return _judge("smoke", res)
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"smoke crashed: {e!r}")
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def smells(d: Path) -> Result:
    d = Path(d)
    srcs = _sources(d, "main")
    if not srcs:
        return Result(False, summary="no Java sources under src/main/java")
    hits, has_frame = [], False
    for f in srcs:
        txt = f.read_text(encoding="utf-8", errors="replace")
        for pat, flags in PLACEHOLDER_PATTERNS:
            if re.search(pat, txt, flags):
                hits.append(f"{f.relative_to(d).as_posix()}: contains '{pat}'")
        has_frame = has_frame or "JFrame" in txt
    if hits:
        return Result(False, summary="placeholder or empty code: " + "; ".join(hits[:5]) +
                      ". Replace it with real logic.")
    if not has_frame:
        return Result(False, summary="no JFrame window code in src/main/java. Create a JFrame in Main.")
    return Result(True, summary="no placeholder code; JFrame window code present")


def install(d: Path, opts: dict | None, build_res: Result) -> Result:
    stage = None
    try:
        d = Path(d)
        wi = _win_install()
        if wi is None:
            return Result(False, summary="win_install.py missing in appforge root")
        jar = _jar_path(d, build_res)
        if not jar.exists():
            return Result(False, summary="no built jar; run appforge verify first")
        stage = Path(tempfile.mkdtemp(prefix="appforge-stage-"))
        shutil.copy2(jar, stage / jar.name)
        r = wi.install_app(_app_name(d), stage, jar.name, KIND)
        inst = (r.details or {}).get("install_dir", "") if r.ok else ""
        if r.ok and inst:
            if opts is not None:
                opts["install_dir"] = inst
            p = evidence_dir(d) / "install-dir.json"
            p.write_text(json.dumps({"install_dir": inst}), encoding="utf-8")
        return r
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"install crashed: {e!r}")
    finally:
        if stage is not None:
            shutil.rmtree(stage, ignore_errors=True)


def post_install(d: Path, opts: dict | None = None) -> Result:
    tmp = None
    try:
        d = Path(d)
        inst = (opts or {}).get("install_dir")
        p = evidence_dir(d) / "install-dir.json"
        if not inst and p.exists():
            inst = json.loads(p.read_text(encoding="utf-8")).get("install_dir")
        if not inst:
            return Result(False, summary="no install_dir recorded - install step did not report one")
        jar = Path(inst) / f"{_slug(d)}.jar"
        if not jar.exists():
            return Result(False, summary=f"installed jar missing: {jar}")
        mainc = _main_class(d)
        if not mainc:
            return Result(False, summary="no Main class found under src/main/java")
        tmp = Path(tempfile.mkdtemp(prefix="appforge-jgui-"))
        probe_dir, perr = _compile_probe(tmp)
        if probe_dir is None:
            return Result(False, summary="could not compile the generic Swing probe (appforge bug)", log=perr)
        res = _run_probe(mainc, jar, evidence_dir(d) / "installed", tmp, probe_dir)
        return _judge("installed app", res)
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"post-install crashed: {e!r}")
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)


def rollback(d: Path, opts: dict | None = None) -> Result:
    try:
        wi = _win_install()
        if wi is None:
            return Result(False, summary="win_install.py missing in appforge root")
        return wi.rollback_app(_app_name(Path(d)))
    except Exception as e:  # noqa: BLE001
        return Result(False, summary=f"rollback failed: {e!r}")
