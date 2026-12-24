#!/usr/bin/env python3
"""Проверка профиля MD1, устойчивости READY и извлечения места ASSERT."""
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "md1_start", Path(__file__).with_name("fleur-md1-start.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class MielProfileTest(unittest.TestCase):
    def run_start(self, responses, *, image=12, extra=0, initial=12, after=9,
                  board=b"xiaomi,miel\0mediatek,mt6781\0", boot="md1:0 | md2:0"):
        self.writes = []
        types = iter((initial, after))
        states = iter(responses)
        clock = [0.0]

        def ioctl(fd, cmd, data=None, mutate=False):
            self.assertEqual(fd, 10)
            if cmd == 0x80044301:
                data[0] = next(states)
            elif cmd == 0x8004431e:
                self.assertEqual(len(data) * data.itemsize, 104)
                data[0], data[1] = image, extra
            elif cmd == 0x8004431f:
                data[0] = next(types)
            elif cmd == 0x4319:
                self.writes.append(("profile", data[0]))
            elif cmd == 0x430d:
                self.writes.append(("start",))
            else:
                self.fail(f"Лишний ioctl {cmd:x}")
            return 0

        def advance(seconds):
            clock[0] += seconds

        out = io.StringIO()
        with patch.object(module.sys, "argv", ["start", "--start", "--miel-lwg",
                                              "--device", "/dev/ccci_ioctl0"]), \
                patch.object(module.sys, "stdout", out), patch.object(module.sys, "stderr", out), \
                patch.object(module.os, "open", return_value=10), patch.object(module.os, "close"), \
                patch.object(module.fcntl, "ioctl", side_effect=ioctl), \
                patch.object(module, "exception_location", return_value=None), \
                patch.object(module.time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(module.time, "sleep", side_effect=advance), \
                patch.object(Path, "read_bytes", return_value=board), \
                patch.object(Path, "read_text", side_effect=["6\n", boot]):
            result = module.main()
        self.elapsed = clock[0]
        self.lines = out.getvalue().splitlines()
        return result

    def test_lwg_before_start(self):
        self.assertEqual(self.run_start([0, 0, 0, 1] + [2]*21), 0)
        self.assertEqual(self.writes, [("profile", 9), ("start",)])
        self.assertGreaterEqual(self.elapsed, 10.5)
        self.assertEqual(self.lines[-1], "ready")

    def test_reject_unverified(self):
        for options in (dict(board=b"xiaomi,fleur\0mediatek,mt6781\0"), dict(boot="md1:1 "),
                        dict(initial=9), dict(image=9), dict(extra=12)):
            with self.subTest(options=options):
                self.assertEqual(self.run_start([0], **options), 1)
                self.assertFalse(self.writes)
        for states in ([2], [0, 1]):
            self.assertEqual(self.run_start(states), 1)
            self.assertFalse(self.writes)

    def test_recheck_before_start(self):
        self.assertEqual(self.run_start([0, 0], after=12), 1)
        self.assertEqual(self.writes, [("profile", 9)])
        self.assertEqual(self.run_start([0, 0, 1]), 1)
        self.assertEqual(self.writes, [("profile", 9)])

    def test_transient_ready_fails(self):
        for latest in (0, 1, 3):
            with self.subTest(state=latest):
                self.assertEqual(self.run_start([0, 0, 0] + [2]*11 + [latest]), 1)
                self.assertNotIn("ready", self.lines)
                self.assertEqual(self.writes, [("profile", 9), ("start",)])


class ExceptionLocationTest(unittest.TestCase):
    def test_exception_freshness(self):
        for before, after, expected in (
                ("old.c:1", "old.c:1", "свежесть отчёта неизвестна"),
                ("old.c:1", "new.c:2", "new.c:2"),
                (None, "new.c:2", "new.c:2"),
                ("old.c:1", None, "перешёл в exception")):
            with self.subTest(before=before, after=after), \
                 patch.object(module.sys, "argv", ["start", "--start", "--device", "/dev/null"]), \
                 patch.object(module.sys, "stderr", new_callable=io.StringIO) as err, \
                 patch.object(module.sys, "stdout", new_callable=io.StringIO), \
                 patch.object(module, "state", side_effect=[0, 3]), \
                 patch.object(module, "exception_location", side_effect=[before, after]), \
                 patch.object(module.fcntl, "ioctl") as ioctl:
                self.assertEqual(module.main(), 1)
                self.assertIn(expected, err.getvalue())
                self.assertNotIn("old.c:1", err.getvalue())
                self.assertEqual(ioctl.call_count, 1)
                self.assertEqual(ioctl.call_args.args[1], module.DO_START)

    def test_location_only(self):
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "report"
            report.write_text("[ASSERT] file:mcu/driver/ccismcore/src/ccismcore_ccci.c line:1898\n"
                              "p1:0x00000000\n", encoding="ascii")
            self.assertEqual(module.exception_location(report),
                             "mcu/driver/ccismcore/src/ccismcore_ccci.c:1898")
            report.write_text("[FATAL] unexpected content", encoding="ascii")
            self.assertIsNone(module.exception_location(report))
            report.write_text("[ASSERT] file:invalid;command line:1", encoding="ascii")
            self.assertIsNone(module.exception_location(report))
            self.assertIsNone(module.exception_location(report.with_name("missing")))


if __name__ == "__main__":
    unittest.main()
