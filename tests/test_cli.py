import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from apkpatcher import cli, core


class CliTests(unittest.TestCase):
    def test_version_and_help(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["--version"]), 0)
            self.assertEqual(cli.main(["help"]), 0)
        self.assertIn("APKpatcher 2.1.0", out.getvalue())
        self.assertIn("apkpatcher patch <apk> <preset...>", out.getvalue())

    def test_patches_filter(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli.main(["patches", "vpn"]), 0)
        self.assertIn("vpn-detection", out.getvalue())
        self.assertNotIn("ads-common", out.getvalue())

    def test_smali2regex_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.smali")
            with open(path, "w", encoding="utf-8") as f:
                f.write("invoke-virtual {v0, p1}, Lx;->y()V")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = cli.main(["smali2regex", "--mode", "p", path])
            self.assertEqual(rc, 0)
            self.assertIn(r"(p\d{1,3})", out.getvalue())

    def test_missing_files_and_bad_options(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            for args in (
                ["sign", "/nonexistent.apk"],
                ["merge", "/nonexistent.apks"],
                ["bypass", "/nonexistent.apk"],
                ["toast", "/nonexistent.apk", "hi"],
                ["dialog", "/nonexistent.apk", "--title", "T"],
                ["info", "/nonexistent.apk"],
                ["verify", "/nonexistent.apk"],
                ["patch", "/nonexistent.apk", "no-logs"],
                ["decode", "/nonexistent.apk"],
                ["compile", "/nonexistent-dir"],
                ["protect", "/nonexistent.apk"],
                ["hbc", "bogus", "a", "b"],
            ):
                with self.assertRaises(SystemExit) as cm:
                    cli.main(args)
                self.assertEqual(cm.exception.code, 1, args)
            self.assertEqual(cli.main(["bogus-command"]), 1)
            with self.assertRaises(SystemExit) as cm:
                cli.main(["sign", "-q"])
            self.assertEqual(cm.exception.code, 1)

    def test_patch_rejects_unknown_preset_before_decode(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "a.apk")
            open(src, "wb").close()
            out = io.StringIO()
            with redirect_stdout(out):
                rc = cli.main(["patch", src, "nosuchpreset"])
            self.assertEqual(rc, 1)
            self.assertIn("unknown preset: nosuchpreset", out.getvalue())
            self.assertIn("available:", out.getvalue())

    def test_default_out(self):
        self.assertEqual(core.default_out("/x/app.apk", "patched"), "/x/app_patched.apk")

    def test_keyboard_interrupt_exits_cleanly(self):
        out = io.StringIO()
        with mock.patch.object(cli, "cli_main", side_effect=KeyboardInterrupt), \
                redirect_stdout(out):
            self.assertEqual(cli.main(["info", "x.apk"]), 130)
        self.assertIn("Interrupted", out.getvalue())

    def test_os_error_reported_without_traceback(self):
        out = io.StringIO()
        with mock.patch.object(cli, "cli_main", side_effect=OSError("disk full")), \
                redirect_stdout(out):
            self.assertEqual(cli.main(["info", "x.apk"]), 1)
        self.assertIn("disk full", out.getvalue())

    def test_run_bg_terminates_child_on_interrupt(self):
        class FakeProc:
            def __init__(self):
                self.terminated = False
            def poll(self):
                return None
            def terminate(self):
                self.terminated = True
            def wait(self, timeout=None):
                return 0
            def kill(self):
                pass

        proc = FakeProc()
        with mock.patch.object(core.subprocess, "Popen", return_value=proc), \
                mock.patch.object(core, "spinner", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                core.run_bg(["sleep", "10"])
        self.assertTrue(proc.terminated)


if __name__ == "__main__":
    unittest.main()
