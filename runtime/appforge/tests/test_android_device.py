"""Offline unit tests for android_device (no phone needed)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import android_device as ad  # noqa: E402

UI_XML = """<?xml version='1.0' encoding='UTF-8' standalone='yes' ?>
<hierarchy rotation="0">
  <node index="0" text="" resource-id="" class="android.widget.FrameLayout" package="com.appforge.demo"
        content-desc="" clickable="false" bounds="[0,0][1080,2400]">
    <node index="0" text="My Tasks" resource-id="com.appforge.demo:id/title" class="android.widget.TextView"
          package="com.appforge.demo" content-desc="" clickable="false" bounds="[40,100][600,180]" />
    <node index="1" text="Add" resource-id="" class="android.widget.Button" package="com.appforge.demo"
          content-desc="" clickable="true" bounds="[40,300][300,380]" />
    <node index="2" text="" resource-id="" class="android.widget.ImageView" package="com.appforge.demo"
          content-desc="Menu" clickable="true" bounds="[900,100][1040,180]" />
    <node index="3" text="Other" resource-id="" class="android.widget.TextView" package="com.other.app"
          content-desc="" clickable="false" bounds="[0,0][10,10]" />
  </node>
</hierarchy>
"""

DEVICES = """List of devices attached
192.168.50.10:37337    device product:pa3qxxx model:SM_S938B device:pa3q transport_id:2
adb-R5TEST00000-AbCdEf._adb-tls-connect._tcp device product:pa3qxxx model:SM_S938B device:pa3q transport_id:1
emulator-5554 offline
"""


class ParseSteps(unittest.TestCase):
    def test_basic_sequence(self):
        steps = ad.parse_steps('tap "Add"; type "Milk"; tap "Save"; expect "Milk"')
        self.assertEqual(steps, [("tap", "Add"), ("type", "Milk"), ("tap", "Save"), ("expect", "Milk")])

    def test_wait_unquoted_and_back_scroll(self):
        steps = ad.parse_steps("wait 1; back; scroll")
        self.assertEqual(steps, [("wait", "1"), ("back", ""), ("scroll", "")])

    def test_semicolon_inside_quotes_and_escaped_quote(self):
        steps = ad.parse_steps('expect "a; b"; tap "Say \\"hi\\""')
        self.assertEqual(steps, [("expect", "a; b"), ("tap", 'Say "hi"')])

    def test_empty_and_whitespace(self):
        self.assertEqual(ad.parse_steps("  ;  ; "), [])

    def test_bad_op_raises(self):
        with self.assertRaises(ValueError):
            ad.parse_steps('click "Add"')

    def test_type_needs_text(self):
        with self.assertRaises(ValueError):
            ad.parse_steps("type")

    def test_escape_input(self):
        self.assertEqual(ad._escape_input("a b"), "a%sb")
        self.assertEqual(ad._escape_input("x&y"), "x\\&y")
        with self.assertRaises(ValueError):
            ad._escape_input("zażółć")


class ParseUi(unittest.TestCase):
    def test_filters_to_package(self):
        nodes = ad.parse_ui_xml(UI_XML, "com.appforge.demo")
        self.assertEqual(len(nodes), 4)
        texts = ad._pkg_texts(nodes)
        self.assertEqual(texts, ["My Tasks", "Add", "Menu"])

    def test_all_packages_and_attributes(self):
        nodes = ad.parse_ui_xml(UI_XML)
        self.assertEqual(len(nodes), 5)
        add = [n for n in nodes if n["text"] == "Add"][0]
        self.assertTrue(add["clickable"])
        self.assertEqual(add["bounds"], (40, 300, 300, 380))
        self.assertEqual(ad._find(nodes, "add")["text"], "Add")
        self.assertEqual(ad._find(nodes, "menu")["desc"], "Menu")

    def test_bad_xml_returns_empty(self):
        self.assertEqual(ad.parse_ui_xml("garbage"), [])
        self.assertEqual(ad.parse_ui_xml("<hierarchy><node>"), [])

    def test_prefix_junk_tolerated(self):
        nodes = ad.parse_ui_xml("UI hierchary dumped to: /sdcard/x.xml\n" + UI_XML, "com.appforge.demo")
        self.assertEqual(len(nodes), 4)

    def test_crash_report_only_for_pkg(self):
        log = ("E AndroidRuntime: FATAL EXCEPTION: main\n"
               "E AndroidRuntime: Process: com.appforge.demo, PID: 1\n"
               "E AndroidRuntime: java.lang.NullPointerException: boom\n"
               "I Other: noise\n"
               "E AndroidRuntime: FATAL EXCEPTION: main\n"
               "E AndroidRuntime: Process: com.other, PID: 2\n")
        rep = ad.crash_report(log, "com.appforge.demo")
        self.assertIn("NullPointerException", rep)
        self.assertNotIn("com.other", rep)
        self.assertEqual(ad.crash_report(log, "com.none"), "")


class Devices(unittest.TestCase):
    def test_parse_and_dedupe_same_phone(self):
        devs = ad.parse_devices_output(DEVICES)
        self.assertEqual(len(devs), 3)
        self.assertEqual(devs[1]["hwid"], "R5TEST00000")
        out = ad.dedupe_devices(devs)
        self.assertEqual(len(out), 2)  # the two S25 entries collapse to one
        phone = [d for d in out if d["model"] == "SM_S938B"]
        self.assertEqual(len(phone), 1)
        self.assertEqual(phone[0]["serial"], "192.168.50.10:37337")  # ip:port preferred

    def test_distinct_hwid_kept(self):
        devs = [{"serial": "a:1", "state": "device", "model": "M", "product": "p", "hwid": "AAA"},
                {"serial": "b:1", "state": "device", "model": "M", "product": "p", "hwid": "BBB"}]
        self.assertEqual(len(ad.dedupe_devices(devs)), 2)


class Unlock(unittest.TestCase):
    def test_unlocks_during_wait(self):
        from unittest import mock
        with mock.patch.dict(ad.os.environ, {"AF_UNLOCK_WAIT": "60"}), \
             mock.patch.object(ad, "_locked", side_effect=[True, True, False]), \
             mock.patch.object(ad, "_sh", return_value=(0, "")), \
             mock.patch.object(ad.time, "sleep"), mock.patch("builtins.print"):
            self.assertTrue(ad.wait_unlocked("S"))

    def test_times_out_when_still_locked(self):
        from unittest import mock
        with mock.patch.dict(ad.os.environ, {"AF_UNLOCK_WAIT": "0"}), \
             mock.patch.object(ad, "_locked", return_value=True), \
             mock.patch.object(ad, "_sh", return_value=(0, "")), \
             mock.patch.object(ad.time, "sleep"), mock.patch("builtins.print"):
            self.assertFalse(ad.wait_unlocked("S"))

    def test_not_locked_returns_immediately(self):
        from unittest import mock
        with mock.patch.object(ad, "_locked", return_value=False), \
             mock.patch.object(ad, "_sh") as sh:
            self.assertTrue(ad.wait_unlocked("S"))
            sh.assert_not_called()


class CrashSummary(unittest.TestCase):
    LOG = ("E AndroidRuntime: FATAL EXCEPTION: main\n"
           "E AndroidRuntime: Process: com.appforge.demo, PID: 1\n"
           "E AndroidRuntime: java.lang.RuntimeException: wrapper\n"
           "E AndroidRuntime: \tat com.appforge.demo.MainActivity.onCreate(MainActivity.kt:12)\n"
           "E AndroidRuntime: Caused by: java.lang.RuntimeException: boom\n"
           "E AndroidRuntime: \tat android.app.Activity.performCreate(Activity.java:9)\n"
           "E AndroidRuntime: \tat com.appforge.demo.Util.load(Util.kt:40)\n")

    def test_root_cause_and_app_frame(self):
        root, frame = ad.crash_summary(self.LOG, "com.appforge.demo")
        self.assertEqual(root, "java.lang.RuntimeException: boom")
        self.assertEqual(frame, "com.appforge.demo.MainActivity.onCreate(MainActivity.kt:12)")

    def test_no_cause_falls_back_to_first_exception(self):
        log = "E AndroidRuntime: java.lang.IllegalStateException: bad\nE AndroidRuntime: \tat x.Y(Z.java:1)\n"
        root, frame = ad.crash_summary(log, "com.appforge.demo")
        self.assertEqual(root, "java.lang.IllegalStateException: bad")
        self.assertEqual(frame, "")


class PollLogic(unittest.TestCase):
    def test_wait_foreground_recovers_on_second_poll(self):
        from unittest import mock
        with mock.patch.object(ad, "_foreground", side_effect=[False, True]), \
             mock.patch.object(ad.time, "sleep") as sl:
            self.assertTrue(ad.wait_foreground("S", "p", 8))
            sl.assert_called_once_with(1)

    def test_wait_foreground_times_out(self):
        from unittest import mock
        with mock.patch.object(ad, "_foreground", return_value=False), \
             mock.patch.object(ad.time, "sleep"):
            self.assertFalse(ad.wait_foreground("S", "p", 0))

    def test_wait_for_pkg_nodes_polls_until_node(self):
        from unittest import mock
        node = {"text": "x", "desc": "", "rid": "", "cls": "", "clickable": False,
                "bounds": (0, 0, 1, 1), "package": "p"}
        with mock.patch.object(ad, "dump_ui", side_effect=[([], ""), ([node], "")]), \
             mock.patch.object(ad.time, "sleep"):
            nodes, _err = ad.wait_for_pkg_nodes("S", "p", 8)
            self.assertEqual(nodes, [node])


class Blank(unittest.TestCase):
    def test_missing_file_is_none(self):
        self.assertIsNone(ad.blank_fraction("does-not-exist.png"))


if __name__ == "__main__":
    unittest.main()
