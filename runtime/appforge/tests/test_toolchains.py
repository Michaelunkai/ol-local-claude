"""Unit tests for toolchains.py: kind -> tools mapping and cache expiry (mocked time)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import toolchains as tc  # noqa: E402


class KindMappingTests(unittest.TestCase):
    def test_android(self):
        self.assertEqual(tc.tools_for_kind("android-compose"),
                         ["java", "javac", "android-sdk", "adb", "gradle-cache"])

    def test_python_and_gui(self):
        self.assertEqual(tc.tools_for_kind("python-cli"), ["python", "pip"])
        self.assertEqual(tc.tools_for_kind("python-gui"), ["python", "pip", "pywinauto"])

    def test_web_app_needs_edge(self):
        self.assertEqual(tc.tools_for_kind("web-app"), ["node", "npm", "msedge"])
        self.assertEqual(tc.tools_for_kind("node-api"), ["node", "npm"])

    def test_native_kinds(self):
        self.assertEqual(tc.tools_for_kind("rust-cli"), ["cargo"])
        self.assertEqual(tc.tools_for_kind("go-cli"), ["go"])
        self.assertEqual(tc.tools_for_kind("cpp-cmake"), ["g++", "cmake"])
        self.assertEqual(tc.tools_for_kind("dotnet-wpf"), ["dotnet"])
        self.assertEqual(tc.tools_for_kind("java-cli"), ["java", "javac"])

    def test_unknown_kind_is_empty(self):
        self.assertEqual(tc.tools_for_kind("cobol-x"), [])

    def test_every_required_tool_is_registered(self):
        kinds = ["android-x", "python-cli", "python-gui", "web-app", "node-api", "rust-cli",
                 "go-cli", "cpp-cmake", "dotnet-wpf", "java-cli"]
        for k in kinds:
            for t in tc.tools_for_kind(k):
                self.assertIn(t, tc.TOOLS, f"{k} needs unregistered tool {t}")

    def test_ensure_unknown_kind_passes(self):
        r = tc.ensure("cobol-x")
        self.assertTrue(r.ok)


class CacheExpiryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._patches = [
            mock.patch.object(tc, "CACHE_FILE", Path(self._tmp.name) / "cache.json"),
            mock.patch.object(tc, "_now", lambda: self.now),
        ]
        for p in self._patches:
            p.start()
        self.now = 1_000_000.0

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self._tmp.cleanup()

    def test_fresh_within_ttl_then_expired(self):
        tc._cache_put("node", "v22.1.0")
        self.now += tc.CACHE_TTL - 1
        self.assertEqual(tc._cache_get("node"), "v22.1.0")
        self.now += 2
        self.assertIsNone(tc._cache_get("node"))

    def test_missing_entry_is_none(self):
        self.assertIsNone(tc._cache_get("go"))

    def test_put_keeps_other_tools(self):
        tc._cache_put("go", "go1.24")
        tc._cache_put("cmake", "cmake 4")
        data = json.loads(tc.CACHE_FILE.read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"go", "cmake"})

    def test_ensure_uses_warm_cache_without_probing(self):
        for t in tc.tools_for_kind("go-cli"):
            tc._cache_put(t, "cached")
        with mock.patch.object(tc, "_probe", side_effect=AssertionError("probed")):
            r = tc.ensure("go-cli")
        self.assertTrue(r.ok)


if __name__ == "__main__":
    unittest.main()
