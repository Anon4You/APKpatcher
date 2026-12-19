import io
import json
import os
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from apkpatcher import core, patch_rules

RULES = os.path.join(os.path.dirname(patch_rules.__file__), "data", "rules.json")


class RulesDataTests(unittest.TestCase):
    def test_bundled_rules_compile(self):
        data = patch_rules.load_rules(RULES)
        self.assertEqual(len(data["presets"]), 30)
        total = 0
        ids = set()
        for preset in data["presets"]:
            self.assertNotIn(preset["id"], ids)
            ids.add(preset["id"])
            for rule in preset["rules"]:
                re.compile(rule["search"])
                total += 1
        self.assertEqual(total, 71)
        self.assertTrue(os.path.isfile(core.RULES_FILE))

    def test_list_entries_and_filter(self):
        entries = patch_rules.list_entries(RULES, "")
        self.assertEqual(len(entries), 30)
        self.assertTrue(all({"id", "group", "count", "label", "note"} <= set(e) for e in entries))
        vpn = patch_rules.list_entries(RULES, "vpn")
        self.assertIn("vpn-detection", [e["id"] for e in vpn])
        self.assertEqual(patch_rules.list_entries(RULES, "zzzz-no-match"), [])

    def test_check_names(self):
        missing, available = patch_rules.check_names(RULES, ["no-logs", "nope"])
        self.assertEqual(missing, ["nope"])
        self.assertIn("no-logs", available)


class ReplacementTests(unittest.TestCase):
    def test_unescape(self):
        self.assertEqual(patch_rules.unescape(r"a\nb\tc\rd\\e"), "a\nb\tc\rd\\e")

    def test_group_refs(self):
        repl = patch_rules.make_repl("$2-$1-$9")
        self.assertEqual(re.sub("(a)(b)", repl, "ab"), "b-a-")

    def test_apply_on_decoded_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            smali_dir = os.path.join(tmp, "smali", "com", "example")
            os.makedirs(smali_dir)
            smali = os.path.join(smali_dir, "A.smali")
            with open(smali, "w", encoding="utf-8") as f:
                f.write("    sget-object v0, Landroid/os/Build;->MODEL:Ljava/lang/String;\n")
            manifest = os.path.join(tmp, "AndroidManifest.xml")
            with open(manifest, "wb") as f:
                f.write(b'<?xml version="1.0"?>\r\n<manifest package="x"/>\r\n')
            out = io.StringIO()
            with redirect_stdout(out):
                rc = patch_rules.apply_rules(RULES, tmp, ["disable-emulator"])
            self.assertEqual(rc, 0)
            with open(smali, encoding="utf-8") as f:
                applied = f.read()
            self.assertIn('const-string v0, "Mi 11x"', applied)
            self.assertNotIn("sget-object", applied)
            self.assertIn("1 replacements in 1 files", out.getvalue())

    def test_manifest_crlf_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "smali"))
            rules = os.path.join(tmp, "rules.json")
            with open(rules, "w", encoding="utf-8") as f:
                json.dump({"presets": [{
                    "id": "t", "label": "t", "rules": [
                        {"search": "foo(.*)", "replace": "bar$1"},
                    ],
                }]}, f)
            manifest = os.path.join(tmp, "AndroidManifest.xml")
            with open(manifest, "wb") as f:
                f.write(b'<?xml version="1.0"?>\r\n<manifest package="fooX"/>\r\n')
            with redirect_stdout(io.StringIO()):
                rc = patch_rules.apply_rules(rules, tmp, ["t"])
            self.assertEqual(rc, 0)
            with open(manifest, "rb") as f:
                data = f.read()
            self.assertIn(b'package="barX"', data)
            self.assertNotIn(b"\r\n", data)

    def test_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                self.assertEqual(patch_rules.apply_rules(RULES, tmp, ["nope"]), 2)
                self.assertEqual(patch_rules.apply_rules(RULES, os.path.join(tmp, "x"), ["no-logs"]), 1)
            with self.assertRaises(ValueError):
                patch_rules.load_rules(os.path.join(tmp, "missing.json"))
            bad = os.path.join(tmp, "bad.json")
            with open(bad, "w", encoding="utf-8") as f:
                f.write("not json")
            with self.assertRaises(ValueError):
                patch_rules.load_rules(bad)


if __name__ == "__main__":
    unittest.main()
