import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from apkpatcher import cli, core


class Dex2cTests(unittest.TestCase):
    def test_requires_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = os.path.join(tmp, "a.apk")
            open(apk, "wb").close()
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
                cli.main(["dex2c", apk, "--no-sign"])
            self.assertEqual(cm.exception.code, 1)

    def test_missing_input(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            cli.main(["dex2c", "/nonexistent.apk", "-f", "filter.txt"])
        self.assertEqual(cm.exception.code, 1)

    def test_builds_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = os.path.join(tmp, "a.apk")
            out = os.path.join(tmp, "out.apk")
            open(apk, "wb").close()

            def fake_run(argv):
                self.assertEqual(argv[0], "dex2c")
                self.assertIn("-f", argv)
                with open(out, "wb") as f:
                    f.write(b"apk")
                return 0

            with mock.patch.object(core, "run_bg", side_effect=fake_run):
                with redirect_stdout(io.StringIO()):
                    rc = cli.main(["dex2c", apk, "-f", "f", "-o", out, "--no-sign"])
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.isfile(out))


class DptShellTests(unittest.TestCase):
    def test_missing_input(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            cli.main(["dpt-shell", "/nonexistent.apk"])
        self.assertEqual(cm.exception.code, 1)

    def test_moves_unsigned_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = os.path.join(tmp, "a.apk")
            out = os.path.join(tmp, "out.apk")
            open(apk, "wb").close()

            def fake_run(argv):
                self.assertEqual(argv[0], "dpt-shell")
                self.assertIn("-x", argv)
                work = argv[argv.index("-o") + 1]
                os.makedirs(work, exist_ok=True)
                with open(os.path.join(work, "a_unsign.apk"), "wb") as f:
                    f.write(b"apk")
                return 0

            with mock.patch.object(core, "run_bg", side_effect=fake_run):
                with redirect_stdout(io.StringIO()):
                    rc = cli.main(["dpt", apk, "-o", out, "--no-sign"])
            self.assertEqual(rc, 0)
            self.assertTrue(os.path.isfile(out))

    def test_verify_sign_embeds_own_keystore_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            apk = os.path.join(tmp, "a.apk")
            out = os.path.join(tmp, "out.apk")
            open(apk, "wb").close()

            def fake_run(argv):
                cfg_path = argv[argv.index("-c") + 1]
                with open(cfg_path, encoding="utf-8") as f:
                    cfg = json.load(f)
                self.assertEqual(cfg["signature"]["alias"], core.KEY_ALIAS)
                self.assertEqual(cfg["signature"]["keystore"], core.KEYSTORE)
                work = argv[argv.index("-o") + 1]
                with open(os.path.join(work, "a_unsign.apk"), "wb") as f:
                    f.write(b"apk")
                return 0

            with mock.patch.object(core, "ensure_keystore", return_value=True), \
                    mock.patch.object(core, "run_bg", side_effect=fake_run), \
                    redirect_stdout(io.StringIO()):
                ok = core.tool_dpt_shell(apk, out, ["--verify-sign"], own_key=True)
            self.assertTrue(ok)
            self.assertTrue(os.path.isfile(out))


if __name__ == "__main__":
    unittest.main()
