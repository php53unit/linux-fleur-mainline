#!/usr/bin/python3
"""Проверка ручного запроса без реального подключения и системной шины."""
import json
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
                                  ip=("address", "dns"), slot=slot, cid=0,
                                  data_port="ccmni5" if slot == 2 else "ccmni0")
                self.assertFalse(on.call_args.args[1]())
                self.assertEqual(data.run(bus, "off", slot), 0)
                off.assert_called_once()
                self.assertTrue(off.call_args.args[1]())

    def test_timeout_after_switch_requires_idle_modem(self):
        for slot in (1, 2):
            bus = MockBus(slot=slot, reg=1, lte=True)
            with patch.object(data, "activate_data") as on:
                self.assertEqual(data.run(bus, "on", slot), 0)
            cancel = on.call_args.kwargs["can_cancel"]
            bus.state = State(True, True, 0, False, slot=3 - slot)
            self.assertFalse(on.call_args.args[1]())
            with patch.object(data.subprocess, "run") as ip:
                idle = json.dumps([{"ifname": d, "addr_info": []} for d in data.DATA_PORTS])
                for code, output, ok in ((0, idle, True), (1, idle, False), (0, b"addr", False),
                                         (0, b"[]", False), (0, b"{}", False)):
                    ip.return_value = data.subprocess.CompletedProcess([], code, output)
                    self.assertEqual(cancel(), ok)
                bus.state = State(True, True, 1, True, ip=("address", "dns"), slot=3 - slot,
                                  cid=0, data_port="ccmni5" if slot == 1 else "ccmni0")
                ip.reset_mock()
                self.assertFalse(cancel())
                ip.assert_not_called()

    def test_cannot_cancel_when_second_link_has_an_address(self):
        bus = MockBus(slot=2, reg=1, lte=True)
        for port in ("ccmni2", "ccmni5", "ccmni9"):
            links = [{"ifname": d, "addr_info": [{}] if d == port else []} for d in data.DATA_PORTS]
            result = data.subprocess.CompletedProcess([], 0, json.dumps(links))
            with patch.object(data.subprocess, "run", return_value=result) as ip:
                self.assertFalse(data.can_cancel(bus))
                ip.assert_called_once()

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

    def test_3g_voice_only_permits_manual_preparation(self):
        bus = MockBus(slot=2)
        bus.state = State(True, True, 0, False, "25002", slot=2, utran=32, attachable=True)
        with patch.object(data, "activate_data") as activate:
            self.assertEqual(data.run(bus, "check", 2), 0)
            activate.assert_not_called()
            self.assertEqual(data.run(bus, "on", 2), 0)
            activate.assert_called_once()
            for slot, tech, operator, packet in ((1, 32, "25002", False), (2, 32, "25001", False),
                                                  (2, 32, "25002", None), (2, 0, "25002", False)):
                bus.state = State(True, True, 1, packet, operator, slot=slot, utran=tech, lte=not tech)
                self.assertEqual(data.run(bus, "on", slot), 4)
            activate.assert_called_once()

    def test_previous_ps_denial_needs_confirmed_voice_only(self):
        bus = MockBus(slot=2)
        with patch.object(data, "activate_data") as activate:
            for voice, attached in ((False, False), (False, True), (True, True)):
                bus.state = State(True, True, 3, attached, "25002", slot=2, utran=32, attachable=voice)
                self.assertEqual(data.run(bus, "on", 2), 4)
            bus.state = State(True, True, 3, False, "25002", slot=2, utran=32, attachable=True)
            self.assertEqual(data.run(bus, "check", 2), 0)
            activate.assert_not_called()
            self.assertEqual(data.run(bus, "on", 2), 0)
            activate.assert_called_once()

    def test_ps_unknown_manual_only_after_confirmed_home_voice(self):
        bus = MockBus(slot=2, reg=4, utran=32)
        with patch.object(data, "activate_data") as activate:
            for voice in (False, True):
                bus.state = State(True, True, 4, False, "25002", slot=2, utran=32, attachable=voice)
                self.assertEqual(data.check(bus, 2, True), 4)
                self.assertEqual(data.run(bus, "check", 2), 0 if voice else 4)
            activate.assert_not_called()
            self.assertEqual(data.run(bus, "on", 2), 0)
            wanted = activate.call_args.args[1]
            self.assertTrue(wanted())
            bus.state = State(True, True, 4, False, "25002", slot=2, utran=32)
            self.assertFalse(wanted())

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
