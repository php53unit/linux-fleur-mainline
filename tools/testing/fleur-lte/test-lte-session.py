#!/usr/bin/env python3
"""Проверка комплекта и порядка запуска LTE."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "session", Path(__file__).with_name("run-lte-session.py"))
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)


class SessionTest(unittest.TestCase):
    def test_manifest_and_loaded_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hashes = {}
            for name in session.FILES:
                (root / name).write_bytes(name.encode())
                hashes[name] = hashlib.sha256(name.encode()).hexdigest()
            (root / "manifest.json").write_text(json.dumps(
                {"kernel": "test", "sha256": hashes}))
            session.verify_bundle(root, "test")
            with self.assertRaises(RuntimeError):
                session.verify_bundle(root, "other")
            (root / session.FILES[0]).write_bytes(b"changed")
            with self.assertRaises(RuntimeError):
                session.verify_bundle(root, "test")
            session.check_modules(root)
            (root / "fleur_ccci").mkdir()
            with self.assertRaises(RuntimeError):
                session.check_modules(root)

    def test_execution_order(self):
        calls = []
        with patch.object(session, "verify_bundle"), \
             patch.object(session, "check_modules"), \
             patch.object(session.os, "geteuid", return_value=0), \
             patch.object(session, "wait_for_device"), \
             patch.object(session, "run", side_effect=lambda cmd: calls.append(cmd)), \
             patch.object(session.sys, "argv", ["session", "--execute", "--activate", "--auto-apn"]):
            self.assertEqual(session.main(), 0)
        self.assertEqual(calls[0][0], "insmod")
        self.assertEqual(calls[0][1].name, "fleur-md1-provider.ko")
        self.assertEqual(calls[1][1].name, "fleur-ccci.ko")
        self.assertEqual(calls[2][1].name, "fleur-md1-start.py")
        self.assertEqual(calls[3][1].name, "fleur-lte-at.py")
        self.assertIn("--default-fallback", calls[3])
        self.assertIn("--auto-apn", calls[3])

    def test_check_never_loads(self):
        with patch.object(session, "verify_bundle"), \
             patch.object(session, "check_modules"), \
             patch.object(session, "run") as run, \
             patch.object(session.sys, "argv", ["session"]):
            self.assertEqual(session.main(), 0)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
