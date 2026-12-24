#!/usr/bin/python3
"""Проверки записи выбора при вызовах адаптера."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fleur_cellular import State
import fleur_mm as mm
import fleur_state as s


class Immediate:
    def __init__(self, result):
        self.value = result

    def result(self):
        return self.value

    def add_done_callback(self, callback):
        callback(self)


class Pool:
    def submit(self, job):
        return Immediate(job())


class BridgeTests(unittest.TestCase):
    def test_save_and_shutdown(self):
        with tempfile.TemporaryDirectory() as d:
            store = s.Store(Path(d) / "state" / "state.json")
            bridge = mm.Bridge.__new__(mm.Bridge)
            bridge.store, bridge.pool = store, Pool()
            bridge.restore = None
            bridge.syncing = bridge.done = bridge.busy = False
            bridge.is_ready = lambda: True
            bridge.radio = type("Radio", (), {"desynced": False})()
            bridge.publish = lambda state: setattr(bridge, "state", state)
            bridge.pending = None
            bridge.sms = mm.Receiver(bridge.radio, Path(d) / "inbox")
            bridge.sms.attempted = True
            bridge.sms.previous[2] = (1, 10)
            connected = State(True, True, 1, True, lte=True, ip=("address", "gateway"))
            with patch.object(mm.GLib, "idle_add", side_effect=lambda fn, *a: fn(*a)), \
                 patch.object(s, "stopping", return_value=False):
                bridge.submit(lambda: connected, action="connect")
                self.assertEqual(store.load(), s.Preference(True, 1, True))
                bridge.submit(lambda: State(True, slot=2), action="slot")
                self.assertEqual(store.load(), s.Preference(True, 2, False))
                bridge.submit(lambda: State(False, slot=2), action="radio")
                self.assertEqual(store.load(), s.Preference(False, 2, False))
                self.assertFalse(bridge.sms.attempted)
                self.assertFalse(bridge.sms.previous)
            store.save(s.Preference(True, 1, True))
            with patch.object(mm.GLib, "idle_add", side_effect=lambda fn, *a: fn(*a)), \
                 patch.object(s, "stopping", return_value=True):
                bridge.submit(lambda: State(True), action="disconnect")
                bridge.submit(lambda: State(False), action="radio")
            self.assertEqual(store.load(), s.Preference(True, 1, True))

    def test_no_automatic_data_even_after_previous_connection(self):
        for slot in (1, 2):
            bridge = mm.Bridge.__new__(mm.Bridge)
            bridge.restore = s.Preference(True, slot, True).checked()
            bridge.syncing = True
            bridge.state = State(True, True, 1, True, lte=True, slot=slot)
            with patch.object(s, "activate_data") as connect:
                bridge.restore_synced(False)
                self.assertIsNone(bridge.restore)
                self.assertFalse(bridge.syncing)
                connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
