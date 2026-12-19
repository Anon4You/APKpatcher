import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from apkpatcher import core

SMALI = """.class public Lcom/x/Main;
.super Landroid/app/Activity;

.method public onCreate(Landroid/os/Bundle;)V
    .locals 1

    invoke-super {p0, p1}, Landroid/app/Activity;->onCreate(Landroid/os/Bundle;)V

    return-void
.end method
"""


class PayloadTests(unittest.TestCase):
    def test_smali_escape(self):
        self.assertEqual(core.smali_escape('a\\b"c\r\nd'), 'a\\\\b\\"c\\nd')

    def test_payloads(self):
        self.assertIn('const-string v1, "hello"', core.payload_standard_toast("hello"))
        self.assertIn("const-string v0, \"<b><font color='#FF0000'>hi</font></b>\"",
                      core.payload_colored_toast("hi", "FF0000"))
        self.assertIn('const-string v1, "aGkgdGhlcmU="', core.payload_base64_toast("hi there"))
        dialog = core.payload_dialog("Title", "Body", "OK")
        self.assertIn("Landroid/app/AlertDialog$Builder;", dialog)
        self.assertIn('const-string v1, "Title"', dialog)
        self.assertIn('const-string v1, "Body"', dialog)
        self.assertIn('const-string v1, "OK"', dialog)
        self.assertIn("DialogInterface$OnClickListener;", dialog)

    def test_splice_idempotent_and_grows_locals(self):
        for payload, need in (
            (core.payload_standard_toast("x"), 2),
            (core.payload_colored_toast("x", "FFFFFF"), 3),
            (core.payload_base64_toast("x"), 2),
            (core.payload_dialog("T", "M", "OK"), 3),
        ):
            out = core.splice_smali(SMALI, payload, need)
            self.assertIsNotNone(out)
            self.assertIn(f"    .locals {need}", out)
            self.assertIn("    # apkpatcher:begin", out)
            self.assertIn("    # apkpatcher:end", out)
            self.assertLess(out.index("invoke-super"), out.index("# apkpatcher:begin"))
            again = core.splice_smali(out, payload, need)
            self.assertEqual(again, out)
            self.assertEqual(again.count("# apkpatcher:begin"), 1)

    def test_splice_keeps_larger_locals_and_grows_registers(self):
        smali = SMALI.replace(".locals 1", ".locals 5")
        out = core.splice_smali(smali, core.payload_standard_toast("x"), 2)
        self.assertIn(".locals 5", out)
        self.assertNotIn(".locals 2", out)

        smali = SMALI.replace(".locals 1", ".registers 2")
        out = core.splice_smali(smali, core.payload_colored_toast("x", "FFFFFF"), 3)
        self.assertIn(".registers 5", out)

        smali = SMALI.replace(".locals 1", ".registers 10")
        out = core.splice_smali(smali, core.payload_colored_toast("x", "FFFFFF"), 3)
        self.assertIn(".registers 10", out)

    def test_splice_without_anchor(self):
        no_oncreate = ".class Lx;\n.method x()V\n.end method\n"
        self.assertIsNone(core.splice_smali(no_oncreate, core.payload_standard_toast("x"), 2))


class ManifestLauncherTests(unittest.TestCase):
    def _launcher(self, xml_text):
        with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False, encoding="utf-8") as f:
            f.write(xml_text)
            path = f.name
        try:
            return core.manifest_launcher(path)
        finally:
            os.unlink(path)

    def test_alias_resolves_target(self):
        xml = """<manifest>
  <application>
    <activity android:name="com.x.Splash">
      <intent-filter>
        <action android:name="android.intent.action.MAIN"/>
        <category android:name="android.intent.category.LAUNCHER"/>
      </intent-filter>
    </activity>
    <activity-alias
        android:name="com.x.Alias"
        android:targetActivity="com.x.Home">
      <intent-filter>
        <action android:name="android.intent.action.MAIN"/>
        <category android:name="android.intent.category.LAUNCHER"/>
      </intent-filter>
    </activity-alias>
  </application>
</manifest>"""
        self.assertEqual(self._launcher(xml), "com.x.Splash")

    def test_alias_first(self):
        xml = """<manifest><application>
    <activity-alias
        android:name="com.x.Alias"
        android:targetActivity="com.x.Home">
      <intent-filter>
        <action android:name="android.intent.action.MAIN"/>
        <category android:name="android.intent.category.LAUNCHER"/>
      </intent-filter>
    </activity-alias>
    <activity android:name="com.x.Other">
      <intent-filter>
        <action android:name="android.intent.action.VIEW"/>
      </intent-filter>
    </activity>
</application></manifest>"""
        self.assertEqual(self._launcher(xml), "com.x.Home")

    def test_missing_and_invalid(self):
        self.assertEqual(self._launcher("<manifest/>"), "")
        self.assertEqual(core.manifest_launcher("/nonexistent/AndroidManifest.xml"), "")


class GuardOutputTests(unittest.TestCase):
    def test_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "a.apk")
            open(src, "wb").close()
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as cm:
                    core.guard_output(src, src)
                self.assertEqual(cm.exception.code, 1)
                with self.assertRaises(SystemExit):
                    core.guard_output(src, "")
                with self.assertRaises(SystemExit):
                    core.guard_output(src, "/")
            core.guard_output(src, os.path.join(tmp, "out.apk"))


if __name__ == "__main__":
    unittest.main()
