#!/usr/bin/python3
"""Проверка CLCC, команд вызова и интерфейса ModemManager без звонка."""
import unittest
from concurrent.futures import Future, ThreadPoolExecutor
import os
import subprocess
import threading
from unittest.mock import Mock, patch

from fleur_cellular import State
from fleur_voice import VoiceBook, VoiceError, dial_command, dtmf_command
import fleur_mm as mm
from gi.repository import Gio


class VoiceTests(unittest.TestCase):
    def test_clcc_incoming_answer_and_end(self):
        book = VoiceBook()
        added, = book.reconcile([["1", "1", "4", "0", "0", "+70000000000", "145"]])
        self.assertEqual(added[0], "added")
        call = added[1]
        self.assertEqual((call.direction, call.state, call.reason), (1, 3, 2))
        changed, = book.reconcile([["1", "1", "0", "0", "0", "+70000000000", "145"]])
        self.assertEqual((changed[2], changed[3], changed[4]), (3, 4, 3))
        ended, = book.reconcile([])
        self.assertEqual((ended[2], ended[3], ended[4]), (4, 7, 4))
        self.assertEqual(book.remove(call.path).number, "+70000000000")
        self.assertEqual(book.calls, {})

    def test_outgoing_waits_for_modem_index_and_reuses_no_path(self):
        book = VoiceBook()
        first = book.create("112")
        with patch("fleur_voice.time.monotonic", return_value=100):
            book.started(first.path)
        with patch("fleur_voice.time.monotonic", return_value=105):
            self.assertEqual(book.reconcile([]), [])
        changed, = book.reconcile([["2", "0", "3", "0", "0", "112", "129"]])
        self.assertEqual(changed[3], 2)
        self.assertEqual(first.index, 2)
        book.reconcile([])
        book.remove(first.path)
        second = book.create("112")
        self.assertNotEqual(first.path, second.path)

    def test_unconfirmed_outgoing_times_out(self):
        book = VoiceBook()
        call = book.create("112")
        with patch("fleur_voice.time.monotonic", return_value=100):
            book.started(call.path)
        with patch("fleur_voice.time.monotonic", return_value=111):
            ended, = book.reconcile([])
        self.assertEqual((ended[3], ended[4]), (7, 6))

    def test_unstarted_call_expires_without_sending_at(self):
        book = VoiceBook()
        with patch("fleur_voice.time.monotonic", return_value=100):
            call = book.create("112")
        with patch("fleur_voice.time.monotonic", return_value=114):
            self.assertEqual(book.reconcile([]), [])
        with patch("fleur_voice.time.monotonic", return_value=116):
            ended, = book.reconcile([])
        self.assertEqual((ended[3], ended[4]), (7, 6))
        with patch("fleur_voice.time.monotonic", return_value=147):
            removed, = book.reconcile([])
        self.assertEqual((removed[0], removed[1].path), ("deleted", call.path))
        self.assertFalse(book.calls)

    def test_invalid_clcc_and_commands_cannot_reach_at(self):
        book = VoiceBook()
        self.assertEqual(book.reconcile([["1", "1", "4", "1", "0"]]), [])
        for rows in ([[["1", "1", "4", "0", "0"], ["1", "0", "0", "0", "0"]],
                      [["1", "1", "6", "0", "0"]], [["x", "1", "0", "0", "0"]]]):
            with self.subTest(rows=rows), self.assertRaises(VoiceError):
                book.reconcile(rows)
        for number in ("", "123;AT+CFUN=0", "+12\r", "*123#", "1" * 21):
            with self.subTest(number=number), self.assertRaises(VoiceError):
                dial_command(number)
        self.assertEqual(dial_command("+79161234567"), "ATD+79161234567;")
        self.assertEqual(dtmf_command("#"), "AT+VTS=#")
        with self.assertRaises(VoiceError):
            dtmf_command("##")

    def test_voice_dbus_contract_and_no_voice_when_unprobed(self):
        state = State(True, True, 1, True, slot=1)
        self.assertNotIn(mm.MV, mm.properties(state)[mm.MODEM])
        book = VoiceBook(mm.CALL_ROOT)
        values = mm.properties(state, book)
        self.assertEqual(values[mm.MODEM][mm.MV]["Calls"].unpack(), [])
        book.create("112")
        values = mm.properties(state, book)
        path, = book.calls
        self.assertEqual(values[mm.MODEM][mm.MV]["Calls"].unpack(), [path])
        self.assertEqual(values[path][mm.C]["State"].unpack(), 0)
        voice = mm.interface(mm.MV)
        self.assertIn("CreateCall", [m.name for m in voice.methods])
        self.assertIn("CallAdded", [s.name for s in voice.signals])
        call = mm.interface(mm.C)
        self.assertIn("Start", [m.name for m in call.methods])
        self.assertIn("StateChanged", [s.name for s in call.signals])

    def test_bridge_create_rejects_bad_number_and_emits_call(self):
        state = State(True, True, 1, True, slot=1)
        radio = Mock(desynced=False)
        radio.snapshot.return_value = state
        bus = Mock()
        bridge = mm.Bridge(bus, radio, Mock(), lambda: True, voice=VoiceBook(mm.CALL_ROOT))
        bridge.slot_authorized = lambda sender: True
        inv = Mock()
        bridge.voice_call(":1.1", mm.MODEM, mm.MV, "CreateCall",
                          mm.V("(a{sv})", ({"number": mm.V("s", "12;AT")},)), inv)
        inv.return_dbus_error.assert_called_once()
        self.assertFalse(bridge.voice.calls)
        inv = Mock()
        bridge.voice_call(":1.1", mm.MODEM, mm.MV, "CreateCall",
                          mm.V("(a{sv})", ({"number": mm.V("s", "112")},)), inv)
        inv.return_value.assert_called_once()
        self.assertEqual(len(bridge.voice.calls), 1)
        self.assertEqual(bus.emit_signal.call_args.args[3], "CallAdded")

    def test_private_bus_exposes_call_without_dialing(self):
        flags = (Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
                 Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
        with subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"],
                              stdout=subprocess.PIPE, text=True) as daemon:
            server = client = None
            try:
                address = daemon.stdout.readline().strip()
                server, client = [Gio.DBusConnection.new_for_address_sync(
                    address, flags, None, None) for _ in range(2)]
                radio = Mock(desynced=False)
                radio.snapshot.return_value = State(True, True, 1, True, slot=1)
                radio.send.return_value = []
                with ThreadPoolExecutor(max_workers=1) as pool:
                    bridge = mm.Bridge(server, radio, pool, lambda: True,
                                       voice=VoiceBook(mm.CALL_ROOT))
                    bridge.slot_authorized = lambda sender: True
                    thread = threading.Thread(target=bridge.run, daemon=True)
                    thread.start()
                    try:
                        def call(path, iface, method, args=None):
                            return client.call_sync(server.get_unique_name(), path, iface,
                                                    method, args, None, 0, 4000, None).unpack()
                        objects, = call(mm.ROOT, mm.OM, "GetManagedObjects")
                        self.assertIn(mm.MV, objects[mm.MODEM])
                        self.assertEqual(call(mm.MODEM, mm.MV, "ListCalls"), ([],))
                        self.assertEqual(call(mm.MODEM, mm.MV, "CallWaitingQuery"), (False,))
                        path, = call(mm.MODEM, mm.MV, "CreateCall",
                                     mm.V("(a{sv})", ({"number": mm.V("s", "112")},)))
                        objects, = call(mm.ROOT, mm.OM, "GetManagedObjects")
                        self.assertNotIn(path, objects)
                        props, = call(path, mm.PROP, "GetAll", mm.V("(s)", (mm.C,)))
                        self.assertEqual(props["Number"], "112")
                        self.assertEqual(call(mm.MODEM, mm.MV, "ListCalls"), ([path],))
                        result = subprocess.run(
                            ["mmcli", "-m", "0", "--voice-list-calls"],
                            env={**os.environ, "DBUS_SYSTEM_BUS_ADDRESS": address},
                            capture_output=True, text=True, timeout=5)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertNotIn("WARNING", result.stderr)
                        self.assertEqual(call(path, mm.C, "Start"), ())
                        radio.voice_command.assert_called_once_with("ATD112;")
                        self.assertEqual(bridge.voice.calls[path].state, 1)
                    finally:
                        bridge.stop()
                        thread.join(timeout=3)
            finally:
                if client:
                    client.close_sync(None)
                if server:
                    server.close_sync(None)
                daemon.terminate()

    def test_voice_poll_does_not_drop_radio_request(self):
        state = State(True, True, 1, True, slot=1)
        radio = Mock(desynced=False)
        radio.snapshot.return_value = state
        radio.send.return_value = []
        radio.enable.return_value = State(False, slot=1)
        jobs = []
        pool = Mock()

        def queue(job):
            future = Future()
            jobs.append((job, future))
            return future

        pool.submit.side_effect = queue
        bridge = mm.Bridge(Mock(), radio, pool, lambda: True, voice=VoiceBook(mm.CALL_ROOT))
        bridge.is_nm = lambda sender: True
        inv = Mock()
        with patch.object(mm.GLib, "idle_add", side_effect=lambda fn, *args: fn(*args)):
            bridge.voice_poll()
            bridge.call(None, ":1.2", mm.MODEM, mm.M, "Enable",
                        mm.V("(b)", (False,)), inv)
            self.assertEqual(len(bridge.pending), 1)
            job, future = jobs.pop(0)
            future.set_result(job())
            self.assertEqual(len(jobs), 1)
            job, future = jobs.pop(0)
            future.set_result(job())
        radio.enable.assert_called_once_with(False)
        inv.return_value.assert_called_once()

    def test_voice_poll_defers_create_call(self):
        state = State(True, True, 1, True, slot=1)
        radio = Mock(desynced=False)
        radio.snapshot.return_value = state
        radio.send.return_value = []
        jobs = []
        pool = Mock()

        def queue(job):
            future = Future()
            jobs.append((job, future))
            return future

        pool.submit.side_effect = queue
        bridge = mm.Bridge(Mock(), radio, pool, lambda: True, voice=VoiceBook(mm.CALL_ROOT))
        bridge.slot_authorized = lambda sender: True
        inv = Mock()
        params = mm.V("(a{sv})", ({"number": mm.V("s", "123")},))
        with patch.object(mm.GLib, "idle_add", side_effect=lambda fn, *args: fn(*args)):
            bridge.voice_poll()
            bridge.call(None, ":1.2", mm.MODEM, mm.MV, "CreateCall", params, inv)
            inv.return_dbus_error.assert_not_called()
            job, future = jobs.pop(0)
            future.set_result(job())
        self.assertEqual(len(bridge.voice.calls), 1)
        inv.return_value.assert_called_once()
        radio.voice_command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
