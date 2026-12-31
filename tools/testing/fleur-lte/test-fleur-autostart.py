#!/usr/bin/python3
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("autostart", Path(__file__).with_name("fleur-autostart.py"))
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)


class AutostartTests(unittest.TestCase):
    def test_missing_tree_is_not_ready(self):
        with patch.object(a.Path, "exists", return_value=False):
            self.assertFalse(a.ready("fs"))
            self.assertFalse(a.ready("rpc"))
        self.assertFalse(a.verified_tree())

    def test_unverified_or_nonram_tree_is_rejected(self):
        info = type("Info", (), {"st_mode": 0o100600, "st_uid": 0})()
        with patch.object(a.Path, "lstat", return_value=info), patch.object(a.Path, "read_text", return_value="fleur-md1-ram-v1\n"), patch.object(a, "private_directory", return_value=True):
            with patch.object(a.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "ext4\n")):
                self.assertFalse(a.verified_tree())
            with patch.object(a.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "tmpfs\n")):
                self.assertTrue(a.verified_tree())

    def test_other_modem_blocks_replacement(self):
        for output, expected in (("No modems were found\n", True), (" /org/freedesktop/ModemManager1/Modem/1", False)):
            with patch.object(a.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, output)):
                self.assertEqual(a.no_other_modems(), expected)

    def test_bridge_requires_actual_services(self):
        with patch.object(a.Path, "read_text", return_value="md1:4 ready"), patch.object(a.Path, "exists", return_value=True), patch.object(a.Path, "is_dir", return_value=True), patch.object(a, "verified_tree", return_value=True), patch.object(a, "service_running", return_value=False):
            self.assertFalse(a.ready("bridge"))


if __name__ == "__main__":
    unittest.main()
