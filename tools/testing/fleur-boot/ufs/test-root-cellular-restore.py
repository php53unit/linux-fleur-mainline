#!/usr/bin/python3
"""Проверки запуска сохранённого Cellular без обращения к телефону."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1] / "fleur-lte"))
spec = importlib.util.spec_from_file_location("restore", here / "root-cellular-restore.py")
restore = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restore)


class RestoreTest(unittest.TestCase):
    def test_disabled_or_missing(self):
        for pref in (None, type("Preference", (), {"radio": False})()):
            with patch.object(restore, "Store") as store, patch.object(restore.subprocess, "run") as run:
                store.return_value.load.return_value = pref
                restore.main()
                run.assert_not_called()

    def test_enabled(self):
        with patch.object(restore, "Store") as store, patch.object(restore.subprocess, "run") as run:
            store.return_value.load.return_value = type("Preference", (), {"radio": True})()
            restore.main()
            run.assert_called_once_with(
                ["systemctl", "--no-block", "start", "fleur-cellular-start.service"],
                check=True, timeout=10)

    def test_invalid_state(self):
        with patch.object(restore, "Store") as store, patch.object(restore.subprocess, "run") as run:
            store.return_value.load.side_effect = RuntimeError("invalid")
            with self.assertRaises(RuntimeError):
                restore.main()
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
