#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import prepare
import update


class RebuildTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.versions = {name: "1" for name in update.PACKAGES}
        stock = {}
        for name in self.versions:
            stock[name] = self.root / name
            stock[name].write_text("Debian")
            (self.root / (name + ".diff")).write_text("patch")
        wrapper = self.root / "fleur"
        wrapper.write_text((str(stock["phosh"]) + "\n") * 3)
        self.enterContext(patch.multiple(update, KIT=self.root, CACHE=self.root,
                                         DATA=self.root / "data", FLEUR=wrapper, STOCK=stock))
        self.enterContext(patch.object(subprocess, "check_output", side_effect=self.query))
        self.enterContext(patch.object(update, "indexes"))
        space = self.enterContext(patch.object(update.shutil, "disk_usage"))
        space.return_value.free = 4 * 1024**3
        self.enterContext(patch.object(update, "sysroot"))
        self.wifi = self.enterContext(patch.object(update, "wifi", return_value=True))
        self.build = self.enterContext(patch.object(update, "build", side_effect=self.compile))
        self.enterContext(patch.dict(update.os.environ, {}))
        self.execute = self.enterContext(patch.object(update.os, "execv"))

    def query(self, cmd, **kwargs):
        name = next(k for k, package in update.PACKAGES.items() if package == cmd[-1])
        version = self.versions[name]
        return f"installed {version} {name} {version.split('+b')[0]}"

    def compile(self, work, usr, name, version):
        path = work / name
        path.write_text(name + version)
        return path

    def local(self, name):
        update.launch(name, ["--version"])
        cmd = self.execute.call_args.args[1]
        self.assertEqual(cmd[-1], "--version")
        if name == "phosh":
            return cmd[0] == "/bin/bash"
        return "SPA_PLUGIN_DIR" in update.os.environ

    def test_upgrade_and_rollback(self):
        self.assertEqual(update.refresh(), 0)
        self.assertTrue(all(self.local(name) for name in self.versions))
        self.build.reset_mock()
        self.versions["phosh"] = "2+b1"
        self.assertFalse(self.local("phosh"))
        self.assertTrue(self.local("pipewire"))
        self.assertEqual(update.refresh(), 0)
        self.assertEqual(self.build.call_args.args[-2:], ("phosh", "2"))
        self.assertTrue(self.local("phosh"))
        self.versions["phosh"] = "1"
        self.assertEqual(update.refresh(), 0)
        self.assertTrue(self.local("phosh"))
        self.build.assert_called_once()

    def test_failure_preserves_both_releases(self):
        update.refresh()
        self.versions["pipewire"] = "2"
        self.build.side_effect = subprocess.CalledProcessError(1, "patch")
        self.assertEqual(update.refresh(), 1)
        self.assertFalse(self.local("pipewire"))
        self.assertTrue(self.local("phosh"))
        self.versions["pipewire"] = "1"
        self.assertTrue(self.local("pipewire"))

    def test_offline_and_corrupt_output(self):
        self.wifi.return_value = False
        update.refresh()
        update.indexes.assert_not_called()
        self.build.assert_not_called()
        self.wifi.return_value = True
        update.refresh()
        update.output("phosh", update.installed("phosh")).write_text("broken")
        self.assertFalse(self.local("phosh"))
        update.STOCK["pipewire"].write_text("changed")
        self.assertFalse(self.local("pipewire"))
        self.assertEqual(update.refresh(), 0)
        self.assertTrue(all(self.local(name) for name in self.versions))

    def test_update_during_build(self):
        key = update.installed("phosh")
        self.versions["phosh"] = "3"
        with self.assertRaises(RuntimeError):
            update.publish("phosh", key, update.STOCK["phosh"])
        self.assertFalse(update.ready("phosh", key))

    def test_no_space_and_new_wrapper(self):
        update.shutil.disk_usage.return_value.free = 1024
        with self.assertRaises(RuntimeError):
            update.refresh()
        self.build.assert_not_called()
        update.FLEUR.write_text("other")
        with self.assertRaises(ValueError):
            update.publish("phosh", update.installed("phosh"), update.STOCK["phosh"])
        self.assertFalse(self.local("phosh"))

    def test_bad_archive(self):
        (self.root / "files").mkdir()
        with patch.object(prepare, "CACHE", self.root), patch.object(subprocess, "run") as run:
            run.side_effect = lambda cmd, **kw: Path(cmd[-2]).write_text("bad")
            with self.assertRaisesRegex(ValueError, "SHA256"):
                prepare.fetch("'https://deb.debian.org/example' x.deb 3 SHA256:" + "0" * 64)


if __name__ == "__main__":
    unittest.main()
