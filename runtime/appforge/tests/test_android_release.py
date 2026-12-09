"""Tests for android_release (version bump parsing, keystore/properties handling).
Run from appforge root:  python -m unittest tests.test_android_release -v
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import android_release as ar  # noqa: E402

GROOVY = """android {
    defaultConfig {
        applicationId 'com.appforge.demo'
        versionCode 7
        versionName '2.3.9'
    }
}
"""
KTS = """android {
    defaultConfig {
        applicationId = "com.appforge.demo"
        versionCode = 1
        versionName = "1.0"
    }
}
"""


class VersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "app").mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, name, text):
        (self.tmp / "app" / name).write_text(text, encoding="utf-8")

    def test_groovy_bump(self):
        self._write("build.gradle", GROOVY)
        self.assertEqual(ar.read_version(self.tmp), (7, "2.3.9"))
        old, new = ar.bump_version(self.tmp)
        self.assertEqual(old, (7, "2.3.9"))
        self.assertEqual(new, (8, "2.3.10"))
        txt = (self.tmp / "app" / "build.gradle").read_text(encoding="utf-8")
        self.assertIn("versionCode 8", txt)
        self.assertIn("versionName '2.3.10'", txt)
        self.assertIn("applicationId 'com.appforge.demo'", txt)

    def test_kts_bump(self):
        self._write("build.gradle.kts", KTS)
        self.assertEqual(ar.read_version(self.tmp), (1, "1.0"))
        old, new = ar.bump_version(self.tmp)
        self.assertEqual(new, (2, "1.1"))
        txt = (self.tmp / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn("versionCode = 2", txt)
        self.assertIn('versionName = "1.1"', txt)
        self.assertEqual(ar.application_id(self.tmp), "com.appforge.demo")

    def test_kts_preferred_over_groovy_missing(self):
        self._write("build.gradle.kts", KTS)
        self.assertEqual(ar._gradle_file(self.tmp).name, "build.gradle.kts")

    def test_no_gradle_file(self):
        with self.assertRaises(ValueError):
            ar.bump_version(self.tmp)

    def test_next_version_name(self):
        self.assertEqual(ar.next_version_name("1.0"), "1.1")
        self.assertEqual(ar.next_version_name("1"), "2")
        self.assertEqual(ar.next_version_name("beta"), "beta.1")


@unittest.skipUnless(shutil.which("keytool") or ar._keytool(), "keytool not available")
class KeystoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_create_then_reuse(self):
        jks1, p1 = ar.ensure_keystore("com.appforge.unittest", "Unit Test App", self.tmp)
        self.assertTrue(jks1.exists())
        self.assertEqual(p1["keyAlias"], "release")
        self.assertEqual(len(p1["storePassword"]), 32)
        self.assertEqual(p1["storePassword"], p1["keyPassword"])
        props_file = self.tmp / "com.appforge.unittest.properties"
        self.assertTrue(props_file.exists())
        jks2, p2 = ar.ensure_keystore("com.appforge.unittest", "Unit Test App", self.tmp)
        self.assertEqual(jks1, jks2)
        self.assertEqual(p1, p2)  # reused, password not regenerated

    def test_props_parse_ignores_comments(self):
        p = self.tmp / "x.properties"
        p.write_text("# c\nstoreFile=a=b.jks\nkeyAlias=release\n", encoding="utf-8")
        d = ar._read_props(p)
        self.assertEqual(d["storeFile"], "a=b.jks")
        self.assertEqual(d["keyAlias"], "release")
        self.assertNotIn("# c", d)


if __name__ == "__main__":
    unittest.main()
