"""Регрессия первого нажатия. Не обращается к сети, D-Bus и оборудованию."""
import sys
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

sys.path.append("/usr/local/lib/fleur-lte")
import fleur_data as data
import fleur_mm as mm
from fleur_cellular import State

OFF = State()
SEARCH = State(power=True, reg=2)
HOME = State(power=True, sim=True, reg=1, attached=True, lte=True)


class Tile(unittest.TestCase):
    def setUp(self):
        self.state = OFF
        self.radio = "disabled"
        self.device = "ttyC0:gsm:disconnected"
        self.started = 0
        self.clock = 0
        self.step = lambda: None
        self.enterContext(patch.object(data, "properties", self.properties))
        self.enterContext(patch.object(data, "nm", self.nm))
        self.blocked = self.enterContext(patch.object(data, "blocked", return_value=False))
        clock = self.enterContext(patch.object(data, "time"))
        clock.monotonic.side_effect = lambda: self.clock
        clock.sleep.side_effect = self.sleep
        self.activate = self.enterContext(patch.object(data, "activate_data"))

    def properties(self, bus, iface=""):
        props = mm.properties(self.state)[mm.MODEM][mm.M + iface]
        return {k: v.unpack() for k, v in props.items()}

    def nm(self, *args):
        if args == ("radio", "wwan", "on"):
            self.started += 1
            self.radio = "enabled"
        elif args == ("-t", "radio", "wwan"):
            return self.radio
        elif args == ("-t", "-f", "DEVICE,TYPE,STATE", "device", "status"):
            return self.device
        else:
            self.fail(args)

    def sleep(self, seconds):
        self.clock += seconds
        self.step()

    def test_first_press(self):
        def step():
            self.state = SEARCH if self.clock < 4 else HOME
            self.device = "" if self.clock < 6 else "ttyC0:gsm:disconnected"
        self.step = step
        self.assertEqual(data.run(None, "on", 1), 0)
        self.assertEqual((self.started, self.clock), (1, 6))
        self.activate.assert_called_once()
        wanted = self.activate.call_args.args[1]
        self.assertTrue(wanted())
        self.blocked.return_value = True
        self.assertFalse(wanted())

    def test_radio_already_on(self):
        self.state, self.radio = HOME, "enabled"
        self.assertEqual(data.run(None, "on", 1), 0)
        self.assertEqual((self.started, self.clock), (0, 0))
        self.activate.assert_called_once()

    def test_check_and_airplane_never_start_radio(self):
        self.assertEqual(data.run(None, "check", 1), 3)
        self.blocked.return_value = True
        self.assertEqual(data.run(None, "on", 1), 3)
        self.assertEqual(self.started, 0)
        self.activate.assert_not_called()

    def test_airplane_during_search(self):
        self.step = lambda: setattr(self.blocked, "return_value", True)
        self.assertEqual(data.run(None, "on", 1), 3)
        self.assertEqual(self.started, 1)
        self.activate.assert_not_called()

    def test_sim2_waits_for_home_network(self):
        self.state = State(slot=2)
        def step():
            if self.clock == 77:
                self.state = replace(HOME, slot=2, operator="25002")
        self.step = step
        self.assertEqual(data.run(None, "on", 2), 0)
        self.assertEqual((self.started, self.clock), (1, 77))
        self.activate.assert_called_once()
        self.assertEqual(self.activate.call_args.args[0], 2)

    def test_off_does_not_wait_for_radio(self):
        self.state = replace(HOME, ip=("192.0.2.2", "192.0.2.1"), cid=0, data_port="ccmni1")
        with patch.object(data, "deactivate_data") as off:
            self.assertEqual(data.run(None, "off", 1), 0)
            off.assert_called_once()
            self.assertTrue(off.call_args.args[1]())
        self.blocked.assert_not_called()
        self.assertEqual((self.clock, self.started), (0, 0))

    def test_cancel_after_press(self):
        self.step = lambda: setattr(self, "radio", "disabled")
        self.assertEqual(data.run(None, "on", 1), 3)
        self.assertEqual(self.started, 1)
        self.activate.assert_not_called()

    def test_changed_sim(self):
        self.step = lambda: setattr(self, "state", replace(HOME, slot=2))
        self.assertEqual(data.run(None, "on", 1), 2)
        self.activate.assert_not_called()

    def test_no_network_or_roaming(self):
        for state in (SEARCH, replace(HOME, reg=5)):
            self.state, self.radio, self.clock = state, "enabled", 0
            self.assertEqual(data.run(None, "on", 1), 4)
            self.assertEqual(self.clock, 120)
            self.activate.assert_not_called()


class Airplane(unittest.TestCase):
    def test_wwan_off_and_hardware_switches(self):
        flags = dict(AirplaneMode=False, HardwareAirplaneMode=False,
                     WwanHardwareAirplaneMode=False, WwanAirplaneMode=True)
        with patch.object(data.Gio, "bus_get_sync") as bus:
            bus.return_value.call_sync.return_value.unpack.return_value = (flags,)
            self.assertFalse(data.blocked())
            for key in ("AirplaneMode", "HardwareAirplaneMode", "WwanHardwareAirplaneMode"):
                flags[key] = True
                self.assertTrue(data.blocked())
                flags[key] = False


class Startup(unittest.TestCase):
    def bridge(self, state):
        radio = Mock()
        radio.snapshot.return_value = state
        return mm.Bridge(Mock(), radio, None, voice=mm.VoiceBook())

    def test_first_ready_sim(self):
        bridge = self.bridge(OFF)
        for state in (SEARCH, HOME, HOME, OFF, HOME):
            bridge.publish(state)
        events = [c.args for c in bridge.bus.emit_signal.call_args_list if c.args[0] == mm.NM]
        self.assertEqual([e[3] for e in events], ["InterfacesRemoved", "InterfacesAdded"])
        path, interfaces = events[1][4].unpack()
        self.assertEqual(path, mm.MODEM)
        self.assertEqual(interfaces[mm.M]["Sim"], mm.SIMS[0])

    def test_no_new_device_with_ready_sim_or_call(self):
        for state in (HOME, OFF):
            bridge = self.bridge(state)
            if not state.sim:
                bridge.voice.add()
            bridge.publish(HOME)
            self.assertFalse(any(c.args[0] for c in bridge.bus.emit_signal.call_args_list))


if __name__ == "__main__":
    unittest.main()
