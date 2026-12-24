#!/usr/bin/python3
"""Проверка целостности рабочей копии без загрузки модулей."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("start", Path(__file__).with_name("fleur-cellular-start.py"))
start = importlib.util.module_from_spec(spec)
spec.loader.exec_module(start)


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.ram, self.base = root / "ram", root / "base"
        self.ram.mkdir(mode=0o700)
        self.base.mkdir(mode=0o700)
        fs = self.ram / "fs"
        fs.mkdir(mode=0o700)
        for n in "ZXYV":
            (fs / n).mkdir(mode=0o700)
        entries = {}
        for i in range(463):
            name = "Z/" + str(i)
            p = fs / name
            p.write_bytes(b"test")
            p.chmod(0o600)
            entries[name] = [hashlib.sha256(b"test").hexdigest(), 0o600]
        manifest = self.ram / "files.json"
        manifest.write_text(json.dumps(entries))
        manifest.chmod(0o600)
        (self.base / "ram-manifest.sha256").write_text(hashlib.sha256(manifest.read_bytes()).hexdigest())
        self.patches = [patch.object(start, "RAM", self.ram), patch.object(start, "BASE", self.base),
                        patch.object(start, "tmpfs", return_value=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_kernel_bundles(self):
        self.assertEqual(start.BUNDLES["6.16.4-fleur"].name, "boot")
        self.assertEqual(start.BUNDLES["6.18.71-fleur"].name, "boot-6.18.71-fleur")
        for release, base in (("other", None), ("6.18.71-fleur", start.BUNDLES["6.16.4-fleur"])):
            with patch.object(start.os, "geteuid", return_value=0), patch.object(start, "BASE", base), \
                    patch.object(start.os, "uname") as uname:
                uname.return_value.release = release
                with self.assertRaisesRegex(RuntimeError, "другое ядро"):
                    start.verify_boot()

    def test_valid(self):
        start.verify_tree()

    def test_tampered_file(self):
        (self.ram / "fs/Z/1").write_bytes(b"changed")
        with self.assertRaises(RuntimeError):
            start.verify_tree()

    def test_symlink(self):
        p = self.ram / "fs/Z/1"
        p.unlink()
        p.symlink_to(self.ram / "fs/Z/2")
        with self.assertRaises(RuntimeError):
            start.verify_tree()

    def test_bridge_timeout_is_retried_without_restart(self):
        timeout = start.subprocess.TimeoutExpired("busctl", 3)
        response = start.subprocess.CompletedProcess(["busctl"], 0, 's "fleur-ccci"')
        with patch.object(start.subprocess, "run", side_effect=[timeout, response]) as call, \
                patch.object(start.time, "sleep"):
            start.wait_for(start.running_bridge, 45)
            self.assertEqual(call.call_count, 2)
            self.assertTrue(all(c.args[0][0] == "busctl" for c in call.call_args_list))

    def test_repeat_never_starts_md1(self):
        attempt = self.ram / "attempt"
        attempt.touch()
        with patch.object(start, "ATTEMPT", attempt), patch.object(start, "verify_boot"), \
             patch.object(start, "md_ready", return_value=True), patch.object(start, "running_bridge", return_value=True), \
             patch.object(start, "status"), patch.object(start, "command") as command, \
             patch.object(start.sys, "argv", ["start", "--start"]):
            self.assertEqual(start.main(), 0)
            command.assert_not_called()

    def test_manifest_tampering(self):
        (self.ram / "files.json").write_text("{}")
        with self.assertRaises(RuntimeError):
            start.verify_tree()


if __name__ == "__main__":
    unittest.main()
