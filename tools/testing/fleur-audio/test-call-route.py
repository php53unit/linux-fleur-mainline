# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

spec=importlib.util.spec_from_file_location("route",Path(__file__).with_name("fleur-call-route.py"))
route=importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)
names=["off","HiFi (Mic, Speaker)","HiFi (Earpiece, Mic)",
       "Voice Call (Mic, Speaker)","Voice Call (Earpiece, Mic)"]
def card(index):
    return [{"id":48,"type":"PipeWire:Interface:Device","info":{
        "props":{"device.name":route.DEVICE},"params":{
        "Profile":[{"index":index}],"EnumProfile":[{"index":i,"name":n} for i,n in enumerate(names)]}}}]
class TestRoute(unittest.TestCase):
    def test_hifi(self):
        self.assertEqual(route.profiles(card(1)),(48,1,4,1,False))
    def test_voice_ear(self):
        self.assertEqual(route.profiles(card(4)),(48,4,4,2,True))
    def test_voice_speaker(self):
        self.assertEqual(route.profiles(card(3)),(48,3,3,1,True))
    def test_missing(self):
        self.assertIsNone(route.profiles([]))
        data=card(1)
        data[0]["info"]["params"]["EnumProfile"].pop()
        self.assertIsNone(route.profiles(data))


class TestModem(unittest.TestCase):
    def error(self, name):
        return route.Gio.DBusError.new_for_dbus_error(
            "org.freedesktop.DBus.Error." + name, "private data")

    def voice_needed(self, *states, direction=2):
        calls = {f"/Call/{i}": state for i, state in enumerate(states)}

        def reply(bus_name, path, iface, method, args, *unused):
            if method == "ListCalls":
                return route.GLib.Variant("(ao)", (list(calls),))
            _, prop = args.unpack()
            value = {"State": calls[path], "Direction": direction}[prop]
            return route.GLib.Variant("(v)", (route.GLib.Variant("i", value),))

        return route.call_active(Mock(call_sync=Mock(side_effect=reply)))

    def test_outgoing_until_hangup(self):
        # Звонилка уже выбрала Speaker. Проверка карты до ответа не должна вернуть HiFi.
        for states in ((1, 2, 4, 5, 4), (1, 2), (1,)):
            with self.subTest(states=states), \
                    patch.object(route, "device_profiles", return_value=route.profiles(card(3))), \
                    patch.object(route, "select_profile") as select:
                saved = None
                for state in states:
                    saved = route.sync_profile(self.voice_needed(state), saved)
                    select.assert_not_called()
                self.assertIsNone(route.sync_profile(self.voice_needed(7), saved))
                select.assert_called_once_with(48, 1)

    def test_pending_incoming_and_waiting(self):
        self.assertIs(self.voice_needed(0), route.OUTGOING_PENDING)
        self.assertIs(self.voice_needed(0, direction=1), False)
        self.assertIs(self.voice_needed(0, 4), True)
        for state in (3, 6, 7):
            with self.subTest(state=state):
                self.assertIs(self.voice_needed(state), False)
        self.assertIs(self.voice_needed(7, 2), True)
        self.assertIs(self.voice_needed(6, 4), True)

    def test_missing_modem(self):
        for name in ("NameHasNoOwner", "ServiceUnknown", "UnknownObject", "UnknownInterface"):
            with self.subTest(name=name):
                bus = Mock()
                bus.call_sync.side_effect = self.error(name)
                self.assertIsNone(route.call_active(bus))

    def test_missing_voice_then_ready(self):
        bus = Mock()
        bus.call_sync.side_effect = [
            self.error("UnknownMethod"), route.GLib.Variant("(s)", ("<node/>",)),
            route.GLib.Variant("(ao)", ([],)),
        ]
        self.assertIsNone(route.call_active(bus))
        self.assertIs(route.call_active(bus), False)
        for request in bus.call_sync.call_args_list:
            self.assertEqual(request.args[6], route.Gio.DBusCallFlags.NO_AUTO_START)

    def test_broken_voice_method(self):
        bus = Mock()
        xml = f'<node><interface name="{route.VOICE}"/></node>'
        bus.call_sync.side_effect = [
            self.error("UnknownMethod"), route.GLib.Variant("(s)", (xml,)),
        ]
        with self.assertRaises(route.GLib.Error):
            route.call_active(bus)

    def test_modem_disappears_during_probe(self):
        bus = Mock()
        bus.call_sync.side_effect = [self.error("UnknownMethod"), self.error("NameHasNoOwner")]
        self.assertIsNone(route.call_active(bus))

    def test_access_error_does_not_log_details(self):
        error = self.error("AccessDenied")
        with patch.object(route.Gio, "bus_get_sync") as bus, patch.object(route, "signal"), \
                patch.object(route.time, "sleep", side_effect=StopIteration), \
                patch("builtins.print") as log:
            bus.return_value.call_sync.side_effect = error
            with self.assertRaises(StopIteration):
                route.main()
        log.assert_called_once_with("Маршрут вызова:",
                                    "org.freedesktop.DBus.Error.AccessDenied", flush=True)

    def test_unexpected_errors(self):
        bus = Mock()
        bus.call_sync.side_effect = self.error("AccessDenied")
        with self.assertRaises(route.GLib.Error):
            route.call_active(bus)
        bus.call_sync.side_effect = [
            route.GLib.Variant("(ao)", (["/Call/1"],)), self.error("UnknownObject"),
        ]
        with self.assertRaises(route.GLib.Error):
            route.call_active(bus)


class TestSwitching(unittest.TestCase):
    def run_route(self, steps):
        # Шаг задаёт время, наличие разговора и фактический профиль карты.
        with patch.object(route.Gio, "bus_get_sync"), patch.object(route, "signal"), \
                patch.object(route, "time") as clock, \
                patch.object(route, "call_active") as active, \
                patch.object(route, "device_profiles") as probe, \
                patch.object(route, "select_profile") as select:
            def tick(_):
                now, talking, index = next(timeline)
                clock.monotonic.return_value = now
                probe.return_value = None if index is None else route.profiles(card(index))
                return talking

            timeline = iter(steps)
            active.side_effect = tick
            with self.assertRaises(StopIteration):
                route.main()
            return select.call_args_list, probe.call_count

    def test_dial_command_pending(self):
        # До подтверждения ATD статус остаётся нулевым дольше периода проверки карты.
        pending = route.OUTGOING_PENDING
        changes, _ = self.run_route([
            (0, False, 1), (1, pending, 3), (6, pending, 3), (11, True, 3), (17, False, 1),
        ])
        self.assertEqual(changes, [])
        changes, _ = self.run_route([(0, pending, 1), (5, pending, 1), (6, False, 1)])
        self.assertEqual(changes, [])
        with patch("builtins.print"):
            changes, _ = self.run_route([
                (0, pending, 3), (15, None, 3), (28, False, 3),
            ])
        self.assertEqual(changes, [call(48, 1)])
        changes, _ = self.run_route([(0, False, 1), (1, pending, 3), (2, False, 3)])
        self.assertEqual(changes, [call(48, 1)])

    def test_wait_once_and_sync_immediately(self):
        with patch("builtins.print") as log:
            changes, reads = self.run_route([
                (0, None, 3), (1, None, 3), (2, False, 3),
                (3, None, 3), (4, False, 3),
            ])
        self.assertEqual(changes, [call(48, 1), call(48, 1)])
        self.assertEqual(reads, 2)
        self.assertEqual(log.call_args_list, [
            call("Маршрут вызова: ожидание голосового интерфейса", flush=True),
            call("Маршрут вызова: голосовой интерфейс готов", flush=True),
        ] * 2)

    def test_wait_during_call_preserves_profile(self):
        with patch("builtins.print"):
            changes, reads = self.run_route([
                (0, None, 1), (1, True, 1), (2, None, 4),
                (3, True, 3), (4, False, 3),
            ])
        self.assertEqual(changes, [call(48, 4), call(48, 1)])
        self.assertEqual(reads, 3)

    def test_late_voice_while_idle(self):
        changes, reads = self.run_route([
            (0, False, 1), (1, False, 1), (5, False, 3), (10, False, 1),
        ])
        self.assertEqual(changes, [call(48, 1)])
        self.assertEqual(reads, 3)

    def test_speaker_during_call_then_restore(self):
        changes, _ = self.run_route([
            (0, False, 2), (1, True, 2), (6, True, 3), (7, False, 3),
        ])
        self.assertEqual(changes, [call(48, 4), call(48, 2)])

    def test_missing_card_at_hangup(self):
        changes, _ = self.run_route([
            (0, True, 1), (1, False, None), (2, False, 4), (7, False, 1),
        ])
        self.assertEqual(changes, [call(48, 4), call(48, 1)])

    def test_card_reset_during_call(self):
        changes, _ = self.run_route([
            (0, True, 1), (5, True, 2), (6, False, 4),
        ])
        self.assertEqual(changes, [call(48, 4), call(48, 4), call(48, 1)])


unittest.main()
