#!/usr/bin/python3
"""Проверка ручного запроса без реального подключения и системной шины."""
import unittest
from unittest.mock import patch

from gi.repository import GLib

import fleur_data as data
import fleur_mm as mm
from fleur_cellular import State


class MockBus:
    def __init__(self, **kwargs):
        kwargs.setdefault("operator", "25002" if kwargs["slot"] == 2 else "MTS 5G")
        self.state = State(power=True, sim=True, attached=True, **kwargs)

    def call_sync(self, name, path, interface, method, args, *unused):
        assert (name, path, interface, method) == (mm.MM, mm.MODEM, mm.PROP, "GetAll")
        iface, = args.unpack()
        return GLib.Variant("(a{sv})", (mm.properties(self.state)[path][iface],))


class Tests(unittest.TestCase):
    def test_manual_and_check(self):
        for slot in (1, 2):
            bus = MockBus(slot=slot, reg=1, lte=True)
            with patch.object(data, "activate_data") as on, patch.object(data, "deactivate_data") as off:
                self.assertEqual(data.run(bus, "check", slot), 0)
                self.assertEqual(data.run(bus, "on", 3 - slot), 2)
                on.assert_not_called()
                self.assertEqual(data.run(bus, "on", slot), 0)
                on.assert_called_once()
                self.assertTrue(on.call_args.args[1]())
                bus.state = State(power=True, sim=True, reg=1, attached=True, lte=True,
                                  ip=("address", "dns"), slot=slot)
                self.assertFalse(on.call_args.args[1]())
                self.assertEqual(data.run(bus, "off", slot), 0)
                off.assert_called_once()
                self.assertTrue(off.call_args.args[1]())

    def test_3g_data_only_for_megafon(self):
        with patch.object(data, "activate_data") as activate:
            for operator in ("МегаФон", "25002", "MegaFon"):
                bus = MockBus(slot=2, reg=1, utran=32, operator=operator)
                self.assertEqual(data.run(bus, "check", 2), 0)
            activate.assert_not_called()
            self.assertEqual(data.run(MockBus(slot=1, reg=1, utran=32), "on", 1), 5)
            self.assertEqual(data.run(MockBus(slot=2, reg=5, utran=32), "on", 2), 4)
            self.assertEqual(data.run(MockBus(slot=2, reg=1, utran=32, operator=""), "on", 2), 5)
            activate.assert_not_called()
            self.assertEqual(data.run(bus, "on", 2), 0)
            activate.assert_called_once()

    def test_reject_without_profile_activation(self):
        with patch.object(data, "activate_data") as on:
            self.assertEqual(data.run(MockBus(slot=2, reg=5, lte=True), "on", 2), 4)
            self.assertEqual(data.run(MockBus(slot=2, reg=1, lte=False), "on", 2), 5)
            bus = MockBus(slot=2, reg=1, lte=True)
            bus.state = State(slot=2)
            self.assertEqual(data.run(bus, "on", 2), 3)
            on.assert_not_called()


if __name__ == "__main__":
    unittest.main()
