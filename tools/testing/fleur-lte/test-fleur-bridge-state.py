#!/usr/bin/python3
"""Проверки записи выбора при вызовах адаптера."""
from concurrent.futures import Future
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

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
    def test_data_restore_indicator(self):
        key = "FleurRestoringData"
        for slot in (1, 2):
            radio = Mock()
            radio.snapshot.return_value = State(True, True, slot=slot)
            for wanted, other, pending in ((True, False, True), (False, False, False),
                                           (True, True, False)):
                target = s.Preference(True, 3 - slot if other else slot, wanted)
                bus = Mock()
                bridge = mm.Bridge(bus, radio, Pool(), restore=target)
                self.assertEqual(bridge.values[mm.MODEM][mm.M][key].unpack(), pending)
                with patch("builtins.print"):
                    bridge.restore_synced("data")
                self.assertFalse(bridge.values[mm.MODEM][mm.M][key].unpack())
                if pending:
                    self.assertEqual(bus.emit_signal.call_args.args[-1].unpack(),
                                     (mm.M, {key: False}, []))
            bridge = mm.Bridge(Mock(), radio, Pool(), restore=s.Preference(True, slot, True))
            bridge.publish(State(True, True, 1, True, ip=("10.0.0.2", "10.0.0.1"),
                                 slot=slot, cid=0, data_port="ccmni0"))
            self.assertFalse(bridge.values[mm.MODEM][mm.M][key].unpack())

    def test_interface_tracks_owned_context_not_cid_index(self):
        for slot, cid, expected in ((1, 0, "ccmni0"), (1, 0, "ccmni9"),
                                    (2, 0, "ccmni5"), (2, 1, "ccmni2")):
            with self.subTest(slot=slot, cid=cid):
                state = State(True, True, 1, True, ip=("10.0.0.2", "10.0.0.1"), slot=slot, cid=cid,
                              data_port=expected)
                props = mm.properties(state)
                self.assertIn((expected, 2), props[mm.MODEM][mm.M]["Ports"].unpack())
                bearer = props[mm.BEARER][mm.B]
                self.assertEqual(bearer["Interface"].unpack(), expected)
                self.assertTrue(bearer["Connected"].unpack())
                self.assertEqual(bearer["Ip4Config"].unpack()["address"], state.ip[0])
        for slot, cid, port in ((1, 1, "ccmni9"), (1, 0, None), (2, 0, None), (1, 0, "ccmni8")):
            with self.assertRaises(mm.Unavailable):
                mm.properties(State(ip=("10.0.0.2", "10.0.0.1"), slot=slot, cid=cid,
                                    data_port=port))

    def test_wait_for_initial_sim_before_publishing(self):
        for slot in (1, 2):
            radio = Mock()
            ready = State(True, True, 1, True, lte=True, slot=slot)
            radio.snapshot.side_effect = [State(True, slot=slot), ready]
            radio.read.side_effect = [[], ["READY"]]
            with patch.object(mm.time, "sleep"):
                state = mm.initial_snapshot(radio)
            props = mm.properties(state)
            self.assertEqual(props[mm.MODEM][mm.M]["Sim"].unpack(), mm.SIMS[slot - 1])
            networks = props[mm.SIMS[slot - 1]][mm.I]["PreferredNetworks"]
            self.assertEqual((networks.get_type_string(), networks.unpack()), ("a(su)", []))
            self.assertEqual([c.args for c in radio.read.call_args_list], [("AT+CPIN?",)] * 2)
            radio.enable.assert_not_called()
            radio.connect.assert_not_called()

    def test_initial_timeout_and_radio_off(self):
        radio = Mock()
        radio.snapshot.return_value = State(True, slot=2)
        radio.read.return_value = ["SIM PIN"]
        with patch.object(mm.time, "sleep"), patch.object(mm.time, "monotonic", side_effect=[0, 0, 15]):
            state = mm.initial_snapshot(radio)
        self.assertFalse(state.sim)
        self.assertEqual(mm.properties(state)[mm.MODEM][mm.M]["Sim"].unpack(), "/")
        radio.read.assert_called_once_with("AT+CPIN?")
        radio.read.reset_mock()
        for state in (State(), State(True, True)):
            radio.snapshot.return_value = state
            self.assertEqual(mm.initial_snapshot(radio), state)
        radio.read.assert_not_called()
        radio.enable.assert_not_called()

    def test_mts_handoff_only_for_sim1(self):
        radio = Mock(slot=2, desynced=False)
        radio.idle.return_value = True
        with tempfile.TemporaryDirectory() as d:
            flag = Path(d) / "pending"
            flag.touch()
            mm.prepare_handoff(radio, flag, 0, slot=1)
            self.assertFalse(flag.exists())
            radio.slot = 1
            flag.touch()
            mm.prepare_handoff(radio, flag, 0)
            radio.prepare_resume.assert_not_called()
            flag.touch()
            mm.prepare_handoff(radio, flag, 0, slot=1)
            self.assertFalse(flag.exists())
            radio.prepare_resume.assert_called_once_with(0)
            radio.connect.assert_not_called()

    def test_update_handoff_is_one_shot_and_never_connects(self):
        radio = Mock(slot=2)
        with tempfile.TemporaryDirectory() as d:
            flag = Path(d) / "pending"
            mm.prepare_handoff(radio, flag)
            radio.prepare_resume.assert_not_called()
            flag.touch()
            radio.idle.return_value = True
            mm.prepare_handoff(radio, flag)
            self.assertFalse(flag.exists())
            mm.prepare_handoff(radio, flag)
            radio.prepare_resume.assert_called_once()
            flag.touch()
            radio.idle.return_value = False
            radio.desynced = False
            mm.prepare_handoff(radio, flag)
            radio.prepare_resume.assert_called_once_with(1)
            radio.idle.return_value = True
            flag.touch()
            mm.prepare_handoff(radio, flag, 0)
            radio.prepare_resume.assert_called_with(0)
            self.assertFalse(flag.exists())
            radio.connect.assert_not_called()

    def test_concurrent_power_off_and_disconnect(self):
        for first, second in (("Enable", "Disconnect"), ("Disconnect", "Enable"),
                              ("SetPowerState", "Disconnect")):
            for polling in (False, True):
                with self.subTest(first=first, polling=polling):
                    self.run_shutdown(first, second, polling)

    def run_shutdown(self, first, second, polling, fail=False, lose_owner=False):
        modem = Mock(desynced=False)
        modem.snapshot.return_value = State(True, True, 1, True, slot=2)
        jobs = []
        def queue(job):
            future = Future()
            jobs.append((job, future))
            return future

        def finish():
            job, future = jobs.pop(0)
            future.set_result(job())

        pool = Mock()
        pool.submit.side_effect = queue
        bridge = mm.Bridge(Mock(), modem, pool, lambda: True)
        bridge.is_nm = Mock(return_value=True)
        modem.enable.return_value = State(slot=2)
        modem.disconnect.side_effect = lambda: bridge.state

        def request(method):
            invocation = Mock()
            iface, params = {"Enable": (mm.M, mm.V("(b)", (False,))),
                             "SetPowerState": (mm.M, mm.V("(u)", (2,))),
                             "Disconnect": (mm.S, mm.V("(o)", ("/",)))}[method]
            bridge.call(None, ":1.2", mm.MODEM, iface, method, params, invocation)
            return invocation

        with patch.object(mm.GLib, "idle_add", side_effect=lambda fn, *args: fn(*args)):
            if polling:
                bridge.submit(modem.snapshot)
            a, b = request(first), request(second)
            b.return_dbus_error.assert_not_called()
            b.return_value.assert_not_called()
            self.assertEqual(len(jobs), 1)
            extra = request(second)
            extra.return_dbus_error.assert_called_once()
            if polling:
                finish()
            if fail:
                jobs.pop(0)[1].set_exception(mm.Unavailable("not idle"))
                a.return_dbus_error.assert_called_once()
            else:
                bridge.is_nm.return_value = not lose_owner
                finish()
                a.return_value.assert_called_once()
            if fail or lose_owner:
                b.return_dbus_error.assert_called_once()
                modem.enable.assert_not_called()
            else:
                finish()
                b.return_value.assert_called_once()
                modem.enable.assert_called_once_with(False)
                modem.disconnect.assert_called_once()
                self.assertFalse(bridge.state.power)
            self.assertFalse(jobs)
            self.assertFalse(bridge.busy)

    def test_no_disable_retry_on_failure_or_owner_change(self):
        self.run_shutdown("Disconnect", "Enable", False, fail=True)
        self.run_shutdown("Disconnect", "Enable", False, lose_owner=True)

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
            bridge.pending = []
            bridge.shutdown = None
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

    def test_restore_data_only_after_saved_connection(self):
        for slot in (1, 2):
            target = s.Preference(True, slot, True)
            store = Mock(load=Mock(return_value=target))
            with patch.object(s, "profile_active", side_effect=[False, True]), \
                 patch("fleur_data.check", return_value=0), \
                 patch.object(s, "activate_data") as connect:
                mm.restore_data(Mock(), store, target, lambda: False)
                connect.assert_called_once()
                self.assertEqual(connect.call_args.args[0], slot)
                self.assertIs(connect.call_args.kwargs["gate"], mm.restore_request)
            with patch.object(s, "activate_data") as connect:
                mm.restore_data(Mock(), store, s.Preference(True, slot, False), lambda: False)
                connect.assert_not_called()

    def test_restore_data_refuses_changed_state_or_wrong_sim(self):
        target = s.Preference(True, 1, True)
        store = Mock(load=Mock(return_value=s.Preference(True, 2, False)))
        with patch.object(s, "activate_data") as connect:
            with self.assertRaises(mm.Unavailable):
                mm.restore_data(Mock(), store, target, lambda: False)
            connect.assert_not_called()
        store.load.return_value = target
        with patch.object(s, "profile_active", return_value=False), \
             patch("fleur_data.check", return_value=2), \
             patch.object(s, "activate_data") as connect:
            with self.assertRaises(mm.Unavailable):
                mm.restore_data(Mock(), store, target, lambda: False)
            connect.assert_not_called()

    def test_late_home_registration(self):
        target = s.Preference(True, 2, True)
        store = Mock(load=Mock(return_value=target))
        for elapsed in (117, 179, 180, 181):
            with patch.object(s, "profile_active", side_effect=[False, False, True]), \
                 patch("fleur_data.check", side_effect=[4, 0]), \
                 patch.object(mm.time, "monotonic", side_effect=[0, 0, elapsed, elapsed]), \
                 patch.object(mm.time, "sleep"), patch.object(s, "activate_data") as connect:
                if elapsed >= 180:
                    with self.assertRaises(mm.Unavailable):
                        mm.restore_data(Mock(), store, target, lambda: False)
                    connect.assert_not_called()
                else:
                    mm.restore_data(Mock(), store, target, lambda: False)
                    connect.assert_called_once()
                    self.assertEqual(connect.call_args.args[0], 2)

    def test_cancel_during_late_registration(self):
        target = s.Preference(True, 2, True)
        for new in (s.Preference(True, 2, False), s.Preference(True, 1, False)):
            store = Mock(load=Mock(side_effect=[target, new]))
            with patch.object(s, "profile_active", return_value=False), \
                 patch("fleur_data.check", return_value=4), patch.object(mm.time, "sleep"), \
                 patch.object(mm.time, "monotonic", side_effect=[0, 0, 117]), \
                 patch.object(s, "activate_data") as connect:
                with self.assertRaises(mm.Unavailable):
                    mm.restore_data(Mock(), store, target, lambda: False)
                connect.assert_not_called()

    def test_restore_data_waits_for_packet_registration(self):
        target = s.Preference(True, 1, True)
        store = Mock(load=Mock(return_value=target))
        with patch.object(s, "profile_active", side_effect=[False, False, True]), \
             patch("fleur_data.check", side_effect=[4, 0, 0]), \
             patch.object(mm.time, "sleep") as sleep, \
             patch.object(s, "activate_data") as connect:
            mm.restore_data(Mock(), store, target, lambda: False)
            sleep.assert_called_once_with(2)
            connect.assert_called_once()


if __name__ == "__main__":
    unittest.main()
