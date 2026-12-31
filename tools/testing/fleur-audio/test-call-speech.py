# SPDX-License-Identifier: GPL-2.0-only
"""Модели P89 и PipeWire без открытия устройств или настоящих звонков."""
import importlib.util
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock, call, patch

from gi.repository import GLib

spec = importlib.util.spec_from_file_location("speech", Path(__file__).with_name("fleur-call-speech.py"))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)


def ack(op):
    return struct.pack("<I4HI", 0xffffffff, 0, op, 4, 0x8003, 0)


class Protocol(unittest.TestCase):
    def test_frames(self):
        self.assertEqual(s.ALIVE.hex(), "ffffffff0000a02f0500000000000000")
        self.assertEqual(s.OFF.hex(), "ffffffff0000212f0500000000000000")
        self.assertEqual(len(s.ON), 150)
        self.assertEqual(s.ON[:22].hex(), "0000000086000000050000008600202fa2a219008000")
        self.assertEqual({i: n for i, n in enumerate(s.ON[22:]) if n}, {
            2: 1, 18: 3, 30: 0xbd, 31: 0xda, 32: 0x18, 33: 0x79, 35: 0x2a,
            36: 1, 37: 0x80, 84: 2})

    def test_alive_once(self):
        data = struct.pack("<II11H", 42, 58, 4, 0x8000, 42, 0xafa0, 0x1234, 26, 32,
                           1, 1, 0xaa55, 0x3000) + b"\xff" * 28
        self.assertTrue(s.alive(data))
        self.assertFalse(s.alive(data[:-1]))
        self.assertFalse(s.alive(bytes(4) + data[4:]))
        self.assertFalse(s.alive(data[:-1] + b"\0"))
        with patch.object(s, "ready", return_value=True), \
                patch.object(s, "read_packet", side_effect=[data, ack(0xaf70)]), \
                patch.object(s.os, "write", return_value=16) as write:
            s.handshake(7)
            write.assert_called_once_with(7, s.ALIVE)

    def test_matching_reply(self):
        self.assertFalse(s.acknowledgement(ack(0xaf21), 0xaf20))
        self.assertFalse(s.acknowledgement(ack(0xaf20)[:-1], 0xaf20))
        self.assertFalse(s.acknowledgement(ack(0xaf20)[:-1] + b"\1", 0xaf20))
        with patch.object(s, "ready", return_value=True), \
                patch.object(s, "read_packet", side_effect=[ack(0xaf90), ack(0xaf20)]), \
                patch.object(s.os, "write", return_value=150) as write:
            s.exchange(7, s.ON)
            write.assert_called_once_with(7, s.ON)

    def test_no_repeat(self):
        for size in (4, 150):
            with patch.object(s, "ready", return_value=True), \
                    patch.object(s.time, "monotonic", side_effect=[0, 4]), \
                    patch.object(s.os, "write", return_value=size) as write:
                with self.assertRaises(RuntimeError):
                    s.exchange(7, s.ON)
                write.assert_called_once_with(7, s.ON)


class Calls(unittest.TestCase):
    def state(self, state, direction=2, slot=2, group=False, count=1):
        fields = {"Plugin": "fleur-ccci", "Calls": ["/Call/1"] * count, "State": state,
                  "Direction": direction, "PrimarySimSlot": slot, "Multiparty": group}

        def get(name, path, iface, method, args, *other):
            return Mock(unpack=lambda: (fields[args.unpack()[1]],))
        return s.call_id(Mock(call_sync=Mock(side_effect=get)))

    def test_outgoing(self):
        for state in (1, 2, 4):
            self.assertEqual(self.state(state), "/Call/1")
        for state in (0, 3, 5, 6, 7):
            self.assertIsNone(self.state(state))

    def test_incoming(self):
        self.assertIsNone(self.state(3, direction=1))
        self.assertEqual(self.state(4, direction=1), "/Call/1")

    def test_other_calls(self):
        for opts in (dict(slot=1), dict(group=True), dict(count=0), dict(count=2)):
            self.assertIsNone(self.state(4, **opts))

    def test_profile_and_mute(self):
        for sink in s.SINKS:
            with patch.object(s, "pactl", side_effect=[sink, s.SOURCE, "Mute: no", "Mute: no"]):
                self.assertEqual(s.endpoints(), (sink, s.SOURCE))
            with patch.object(s, "pactl", side_effect=[sink, s.SOURCE, "Mute: no", "Mute: yes"]):
                self.assertIsNone(s.endpoints())
        with patch.object(s, "pactl", side_effect=["HiFi", s.SOURCE]):
            self.assertIsNone(s.endpoints())


class Power(unittest.TestCase):
    def setUp(self):
        self.session = s.Speech(7)
        self.bus = Mock()
        self.call = self.enterContext(patch.object(s, "call_id", return_value="/Call/1"))
        self.pair = self.enterContext(patch.object(s, "endpoints", return_value=("speaker", "mic")))
        self.run = self.enterContext(patch.object(s, "running", return_value=True))
        self.wire = self.enterContext(patch.object(s, "exchange"))
        self.play, self.mic = Mock(), Mock()
        self.play.poll.return_value = self.mic.poll.return_value = None
        self.spawn = self.enterContext(patch.object(s.subprocess, "Popen",
                                                    side_effect=[self.play, self.mic]))
        self.enterContext(patch.object(s.time, "sleep"))

    def test_connect_and_release(self):
        self.session.update(self.bus)
        self.session.update(self.bus)
        self.assertEqual(self.spawn.call_count, 2)
        self.assertEqual(self.spawn.call_args_list[0].kwargs["stdin"].name, "/dev/zero")
        self.assertEqual(self.spawn.call_args_list[1].kwargs["stdout"], s.subprocess.DEVNULL)
        self.call.return_value = None
        self.session.update(self.bus)
        self.session.stop()
        self.assertEqual(self.wire.call_args_list, [call(7, s.ON), call(7, s.OFF)])
        for proc in (self.play, self.mic):
            proc.terminate.assert_called_once()
            proc.wait.assert_called_once()

    def test_cancel_during_start(self):
        self.call.side_effect = ["/Call/1", None]
        self.session.update(self.bus)
        self.wire.assert_not_called()
        self.mic.terminate.assert_called_once()

    def test_no_pcm(self):
        self.run.return_value = False
        self.session.update(self.bus)
        self.wire.assert_not_called()
        self.play.terminate.assert_called_once()
        self.mic.terminate.assert_called_once()

    def test_voice_muted(self):
        self.session.update(self.bus)
        self.pair.return_value = None
        self.session.update(self.bus)
        self.assertEqual(self.wire.call_args_list, [call(7, s.ON), call(7, s.OFF)])

    def test_lost_call(self):
        self.session.update(self.bus)
        self.call.side_effect = GLib.Error("call disappeared")
        self.session.update(self.bus)
        self.mic.terminate.assert_called_once()
        self.wire.assert_called_with(7, s.OFF)

    def test_unconfirmed_on(self):
        self.wire.side_effect = [RuntimeError("timeout"), None]
        with self.assertRaises(RuntimeError):
            self.session.update(self.bus)
        self.session.stop()
        self.session.stop()
        self.assertEqual(self.wire.call_args_list, [call(7, s.ON), call(7, s.OFF)])


if __name__ == "__main__":
    unittest.main()
