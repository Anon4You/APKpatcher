import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr

from apkpatcher import smali2regex


class ConvertTests(unittest.TestCase):
    def test_modes(self):
        text = "invoke-virtual {v0, p1}, Lfoo;->bar(II)V"
        self.assertEqual(
            smali2regex.convert(text, "both"),
            r"(invoke-virtual \{([pv]\d{1,3}), ([pv]\d{1,3})\}, Lfoo;->bar\(II\)V)",
        )
        self.assertEqual(
            smali2regex.convert(text, "v"),
            r"(invoke-virtual \{(v\d{1,3}), (v\d{1,3})\}, Lfoo;->bar\(II\)V)",
        )
        self.assertEqual(
            smali2regex.convert(text, "p"),
            r"(invoke-virtual \{(p\d{1,3}), (p\d{1,3})\}, Lfoo;->bar\(II\)V)",
        )

    def test_escapes_meta_and_keeps_non_registers(self):
        self.assertEqual(smali2regex.convert("a.b(c)", "both"), r"(a\.b\(c\))")
        self.assertEqual(smali2regex.convert("v1234 p0x v12", "both"), r"(v1234 p0x ([pv]\d{1,3}))")

    def test_cli_errors(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(smali2regex.main(["smali2regex", "--bogus"]), 2)
            self.assertEqual(smali2regex.main(["smali2regex", "--mode", "x"]), 2)
            self.assertEqual(smali2regex.main(["smali2regex", "/nonexistent/x.smali"]), 1)

    def test_cli_file_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.smali")
            with open(path, "w", encoding="utf-8") as f:
                f.write("const/4 v0, 0x0\n\n")
            out = io.StringIO()
            from contextlib import redirect_stdout
            with redirect_stdout(out):
                rc = smali2regex.main(["smali2regex", "--mode", "v", path])
            self.assertEqual(rc, 0)
            self.assertEqual(out.getvalue().strip(), r"(const/4 (v\d{1,3}), 0x0)")


if __name__ == "__main__":
    unittest.main()
