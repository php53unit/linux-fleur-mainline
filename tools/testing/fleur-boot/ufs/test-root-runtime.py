#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверка прав каталогов, создаваемых до запуска systemd."""
import ast
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


class RuntimeTest(unittest.TestCase):
    def test_trace_without_usb(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            console = base / "console"
            console.touch()
            printk = base / "printk"
            printk.touch()
            usb = base / "usb-open"
            usb.write_text("exit 1\n")
            script = (HERE / "root-trace-start.sh").read_text()
            script = script.replace(">/dev/console", ">>" + str(console))
            script = script.replace("/dev/console", str(console))
            script = script.replace("/proc/sys/kernel/printk", str(printk))
            script = script.replace("/dev/ttyGS0", str(base / "no-tty"))
            script = script.replace("/usb-open", str(usb))
            subprocess.run(["sh", "-c", script + "\necho MIEL-STAGE; trap - EXIT\n"], check=True)
            self.assertIn("MIEL-STAGE", console.read_text())
            self.assertIn("MIEL TRACE USB UNAVAILABLE", console.read_text())
            self.assertEqual(printk.read_text().strip(), "4")

    def test_private_init_umask(self):
        tree = ast.parse((HERE / "build-root.py").read_text())
        handoff = next(node.value.value for node in ast.walk(tree)
                       if isinstance(node, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == "handoff" for t in node.targets))
        setup = handoff.decode().split("umask 022", 1)[1]
        setup = "umask 022" + setup
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            run = base / "run"
            (run / "fleur-ufs").mkdir(parents=True, mode=0o700)
            (run / "sshd").mkdir(mode=0o700)
            for name in ("root-cellular-restore.py", "root-cellular-restore.service",
                         "root-cellular-start.conf", "root-boot-report.service", "root-boot-report.sh"):
                (base / name).write_text("test")
            setup = setup.replace("/run/", str(run) + "/").replace("/root-", str(base) + "/root-")
            subprocess.run(["sh", "-ec", "umask 077; stop_root() { exit 1; };\n" + setup],
                           check=True, preexec_fn=lambda: os.umask(0o077))
            mode = lambda p: stat.S_IMODE(p.stat().st_mode)
            for path in (run / "systemd", run / "systemd/system", run / "sshd"):
                self.assertEqual(mode(path), 0o755, path)
            self.assertEqual(mode(run / "fleur-ufs"), 0o700)
            units = run / "systemd/system"
            self.assertEqual(mode(units / "fleur-ufs-cellular-restore.service"), 0o644)
            self.assertTrue((units / "multi-user.target.wants/fleur-ufs-boot-report.service").is_file())
            self.assertTrue((units / "multi-user.target.wants/fleur-ufs-cellular-restore.service").is_file())


if __name__ == "__main__":
    unittest.main()
