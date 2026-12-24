#!/usr/bin/env python3
"""CMUX basic mode на модели без устройства, SIM, сети и D-Bus."""
import contextlib
import io
import unittest
import fleur_cmux as m


class Peer(m.Link):
    def __init__(self, accept=True, close_ok=True):
        super().__init__(None)
        self.accept = accept
        self.close_ok = close_ok
        self.writes = []
        self.rx = bytearray()

    def write(self, packet):
        self.writes.append(packet)
        if packet == m.START.encode() + b"\r":
            self.rx.extend(b"\r\nOK\r\n+CMUX: READY\r\n" if self.accept
                           else b"\r\n+CME ERROR: 57\r\n")
            return
        dlci, op, data = m.pop_frame(bytearray(packet))
        if op in (m.SABM, m.DISC):
            self.rx.extend(m.frame(dlci, m.UA))
            if dlci and op == m.SABM:
                self.rx.extend(m.frame(0, m.UIH, b"\xe3\x05\x0f\x8d", response=True))
        elif not dlci:
            if data == m.CLD and self.close_ok:
                self.rx.extend(m.frame(0, m.UIH, m.CLOSED, response=True))
            else:
                assert data in (m.CLD, b"\xe1\x05\x0f\x8d")
        else:
            assert dlci == 3
            reply = {b"AT\r": b"", b"AT+CPIN?\r": b"+CPIN: READY",
                     b"AT+CFUN?\r": b"+CFUN: 1", b"AT+EFUN?\r": b"+EFUN: 1",
                     b"AT+CEREG?\r": b"+CEREG: 0,1", b"AT+CGATT?\r": b"+CGATT: 1",
                     b"AT+COPS?\r": b'+COPS: 0,0,"Test",7'}[data]
            self.rx.extend(m.frame(3, m.UIH, b"\r\n" + reply[:2], True))
            self.rx.extend(m.frame(3, m.UIH, reply[2:] + b"\r\nOK\r\n", True))

    def receive(self, deadline):
        if not self.rx:
            raise TimeoutError()
        self.wire.extend(self.rx[:2])
        del self.rx[:2]


class TestMux(unittest.TestCase):
    def test_reference(self):
        self.assertEqual(m.frame(0, m.SABM).hex(), "f9033f011cf9")
        self.assertEqual(m.frame(0, m.UA).hex(), "f9037301d7f9")

    def test_fragmented(self):
        for length in (0, 1, 127, 128, 255, 512):
            payload = bytes([m.FLAG])*length
            packet = m.frame(3, m.UIH, payload)
            buf = bytearray()
            for octet in packet[:-1]:
                buf.append(octet)
                self.assertIsNone(m.pop_frame(buf))
            buf.append(packet[-1])
            self.assertEqual(m.pop_frame(buf), (3, m.UIH, payload))

    def test_bad_header_fcs_and_shared_flag(self):
        bad = bytearray(m.frame(0, m.UA))
        bad[-2] ^= 1
        buf = b"noise" + bad + m.frame(3, m.UA)[1:]
        self.assertEqual(m.pop_frame(bytearray(buf)), (3, m.UA, b""))

    def test_reject(self):
        dev = Peer(accept=False)
        self.assertFalse(dev.session())
        self.assertEqual(dev.mode, "plain")
        self.assertEqual(len(dev.writes), 1)

    def test_switch_back(self):
        dev = Peer()
        self.assertTrue(dev.session())
        self.assertEqual(dev.mode, "closing")
        self.assertEqual(dev.writes[-1], m.frame(0, m.UIH, m.CLD))

    def test_selection_requires_ready_idle_sim(self):
        for pin, reg, expected in (("READY", "0", 1), ("READY", "2", 0),
                                   ("READY", "3", 0), ("SIM PIN", "0", 0),
                                   ("READY", None, 0)):
            with self.subTest(pin=pin, reg=reg):
                dev = Peer()
                sent = []
                raw = dev.command

                def respond(text, timeout=6):
                    sent.append(text)
                    if text == "AT+CPIN?":
                        return [[pin]]
                    if text == "AT+CEREG?" and "AT+EOPS=0" not in sent:
                        return [["0", reg]] if reg is not None else []
                    if text == "AT+EOPS=0":
                        return []
                    return raw(text, timeout)

                dev.command = respond
                self.assertEqual(dev.session(), bool(expected))
                self.assertEqual(sent.count("AT+EOPS=0"), expected)
                self.assertEqual(dev.mode, "closing")

    def test_no_close(self):
        dev = Peer(close_ok=False)
        with self.assertRaises(TimeoutError):
            dev.session()
        self.assertEqual(dev.mode, "mux")
        self.assertEqual(dev.writes[-1], m.frame(0, m.UIH, m.CLD))

    def test_port_timeout_still_closes(self):
        dev = Peer()
        dev.command = self.fail_timeout
        with self.assertRaises(TimeoutError):
            dev.session()
        self.assertEqual(dev.mode, "closing")

    def fail_timeout(self, *_):
        raise TimeoutError()


if __name__ == "__main__":
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main()
