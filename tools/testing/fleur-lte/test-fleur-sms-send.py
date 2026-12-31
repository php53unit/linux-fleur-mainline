#!/usr/bin/python3
"""Проверки отправки на модели AT без телефона и сети."""
import os
import socket
import threading
import unittest
from unittest.mock import patch

from fleur_pdu import unpack
from fleur_submit_pdu import address, encode
import fleur_sms_send as send
from fleur_cellular import at, Unavailable


def contents(item):
    length, hexdata = item
    pdu = bytes.fromhex(hexdata)
    assert pdu[0] == 0 and len(pdu)-1 == length
    digits = pdu[3]
    i = 5 + (digits+1)//2
    pid, dcs, size = pdu[i:i+3]
    return pdu[1], dcs, size, pdu[i+3:]


class Encoding(unittest.TestCase):
    def test_address(self):
        self.assertEqual(address("+12345").hex(), "05912143f5")
        for value in ("", "+1", "123;AT", "１２３", "123 456", "1"*16):
            with self.assertRaises(ValueError):
                encode(value, "test")

    def test_gsm(self):
        for body in ("hellohello", "A^{}€"*15):
            parts = encode("+12345", body, 7)
            self.assertEqual(len(parts), 1)
            flags, dcs, size, data = contents(parts[0])
            self.assertEqual((flags, dcs), (1, 0))
            self.assertEqual(unpack(data, size), body)

    def test_long(self):
        for body in ("a"*161, "^"*180, "Привет 🌍 "*35):
            parts = encode("+12345", body, 42)
            decoded = []
            for i, part in enumerate(parts, 1):
                flags, dcs, size, data = contents(part)
                self.assertEqual((flags, data[:6]), (0x41, bytes([5,0,3,42,len(parts),i])))
                self.assertLessEqual(len(data), 140)
                decoded.append(data[6:].decode("utf-16-be") if dcs == 8
                               else unpack(data, size-7, 49))
            self.assertEqual("".join(decoded), body)

    def test_limits(self):
        for body in ("", "  ", "\0", "я"*1000, "\ud800"):
            with self.assertRaises((ValueError, UnicodeError)):
                encode("123", body)


class Transport(unittest.TestCase):
    def run_exchange(self, response):
        a,b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        received = []
        def model():
            command = b.recv(100)
            received.append(command)
            if response == "reject":
                b.sendall(b"\r\n+CMS ERROR: 500\r\n")
                return
            b.sendall(b"\r\n> ")
            payload = b.recv(1024)
            received.append(payload)
            b.sendall(b"\r\n+CMGS: 12\r\nOK\r\n")
        thread = threading.Thread(target=model)
        thread.start()
        modem = at["AT"](a.fileno())
        result = send.exchange(modem, 3, "001122")
        thread.join(2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(received[0], b"AT+CMGS=3\r")
        if response != "reject":
            self.assertEqual(received[1], b"001122\x1a")
        return result

    def test_accept(self):
        self.assertTrue(self.run_exchange("ok"))

    def test_reject(self):
        self.assertFalse(self.run_exchange("reject"))

    def test_channel_and_partial(self):
        class Radio:
            slot = 1
            desynced = False
            modem = object()
            def verify(self, slot): pass
            def mask(self): return 3
            def verify_channel(self, slot): pass
            def read(self, cmd): return ["0","1"] if "CREG" in cmd else ["READY"]
            def send(self, cmd): return [["0"]]
        radio = Radio()
        with patch.object(send, "exchange", side_effect=[True, False]) as ex:
            result = send.send(radio, 1, "12345", "x"*161)
            self.assertEqual(result, {"state":"failed", "sent":1, "total":2})
            self.assertEqual(ex.call_count, 2)
        with patch.object(send, "exchange", side_effect=TimeoutError) as ex:
            self.assertEqual(send.send(radio, 1, "12345", "x")["state"], "unknown")
            self.assertTrue(radio.desynced)
            self.assertEqual(ex.call_count, 1)

    def test_peer_requires_idle(self):
        class Radio:
            slot = 1
            def verify(self, slot): pass
            def mask(self): return 3
            def check_idle(self): raise Unavailable("data active")
        with patch.object(send, "exchange") as ex:
            self.assertEqual(send.send(Radio(), 2, "12345", "test")["state"], "unavailable")
            ex.assert_not_called()


if __name__ == "__main__":
    unittest.main()
