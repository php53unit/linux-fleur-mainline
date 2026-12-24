#!/usr/bin/env python3
"""Офлайн-проверки CID 0 и 1, DNS и отката маршрутов."""
from contextlib import nullcontext
import json
import socket
import ssl
import struct
import unittest
from unittest.mock import MagicMock, Mock, patch

import ccmni_probe as probe


SRC = "10.1.2.3"
DNS = "10.2.3.4"
HOST = "deb.debian.org"


def replies():
    return {
        "AT": [],
        "AT+CGACT?": ["0,1", "1,0"],
        'AT+EPDN=0,"ran"': ['0,"ran",1'],
        "AT+CGPADDR=0": [f'0,"{SRC}"'],
        'AT+EPDN=0,"addr"': [f'0,"addr",1,"{SRC}"', '0,"addr",5,"::1"'],
        "AT+CGCONTRDP=0": [f'0,5,"internet",,,"{DNS}"', '0,5,"internet",,,"::1"'],
    }


def modem(data):
    return Mock(command=lambda c, p: data[c])


class ProbeTest(unittest.TestCase):
    def test_live_dual_stack_with_empty_local_field(self):
        self.assertEqual(probe.context(modem(replies())), (SRC, DNS))

    def test_cid1_requires_matching_identity_and_address(self):
        data = {"AT": [], "AT+CGACT?": ["0,0", "1,1"],
                'AT+EPDN=1,"ran"': ['1,"ran",1'],
                "AT+CGPADDR=1": [f'1,"{SRC}"'],
                'AT+EPDN=1,"addr"': [f'1,"addr",1,"{SRC}"'],
                "AT+CGCONTRDP=1": [f'1,5,"internet",,,"{DNS}"']}
        self.assertEqual(probe.context(modem(data), 1), (SRC, DNS))
        for key, value in (("AT+CGACT?", ["0,1", "1,1"]),
                           ("AT+CGACT?", ["0,0", "1,1", "1,1"]),
                           ('AT+EPDN=1,"ran"', ['0,"ran",1']),
                           ("AT+CGPADDR=1", [f'0,"{SRC}"']),
                           ('AT+EPDN=1,"addr"', ['1,"addr",1,"10.1.2.4"']),
                           ("AT+CGCONTRDP=1", [f'1,5,"internet.mts.ru",,,"{DNS}"'])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                probe.context(modem({**data, key: value}), 1)

    def test_refuse_ambiguous_or_mismatched_context(self):
        for key, value in (
                ("AT+CGACT?", ["0,0"]), ("AT+CGACT?", ["0,1", "0,1"]),
                ('AT+EPDN=0,"ran"', ['0,"ran",0']),
                ('AT+EPDN=0,"addr"', ['0,"addr",1,"10.1.2.4"']),
                ("AT+CGCONTRDP=0", ['0,5,"ims",,,10.2.3.4']),
                ("AT+CGCONTRDP=0", ['0,5,"internet",,,127.0.0.1']),
                ("AT+CGCONTRDP=0", ['0,5,"internet",10.1.2.4,,10.2.3.4'])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                probe.context(modem({**replies(), key: value}))

    def test_dns_and_cname(self):
        req = probe.query(HOST)
        header = req[:2] + struct.pack("!5H", 0x8180, 1, 2, 0, 0) + req[12:]
        alias = b"\x03www\xc0\x10"
        cname = b"\xc0\x0c" + struct.pack("!HHIH", 5, 1, 20, len(alias)) + alias
        response = header + cname + alias + struct.pack("!HHIH", 1, 1, 20, 4) + b"\x01\x02\x03\x04"
        self.assertEqual(probe.answer(req, response), "1.2.3.4")
        for bad in (bytes([response[0] ^ 1]) + response[1:],
                    response[:2] + b"\x83" + response[3:], response[:-1],
                    response[:-4] + b"\x7f\0\0\1", response.replace(b"www", b"bad", 1),
                    header + b"\xc0" + bytes([len(req)])):
            with self.assertRaises(ValueError):
                probe.answer(req, bad)

    def test_split_dns_tcp_and_eof(self):
        stream = Mock()
        stream.recv.side_effect = [b"x", b"yz", b""]
        self.assertEqual(probe.exact(stream, 3), b"xyz")
        with self.assertRaises(ValueError):
            probe.exact(stream, 2)

    def test_bound_socket(self):
        with patch.object(socket, "socket") as factory:
            sock = factory.return_value.__enter__.return_value
            sock.getsockname.return_value = (SRC, 10000)
            with probe.connect(SRC, DNS, 53):
                sock.setsockopt.assert_called_once_with(socket.SOL_SOCKET, socket.SO_BINDTODEVICE,
                                                       b"ccmni0\0")
                sock.bind.assert_called_once_with((SRC, 0))
                sock.connect.assert_called_once_with((DNS, 53))

    def test_rollback_after_route_mismatch(self):
        calls = []

        def ip(*args):
            calls.append(args)
            if "address" in args and "show" in args:
                return b'[{"flags":["NOARP"],"addr_info":[]}]'
            if "get" in args:
                return json.dumps([{"dev": "wlan0", "gateway": "10.2.3.1"}])
            return b""

        with patch.object(probe, "ip", ip), self.assertRaises(ValueError):
            with probe.temporary_link(SRC), probe.host_route(SRC, DNS):
                self.fail("неверный маршрут принят")
        self.assertEqual(calls[-3][:4], ("-4", "route", "del", DNS + "/32"))
        self.assertEqual(calls[-2][:4], ("-4", "address", "del", SRC + "/32"))
        self.assertEqual(calls[-1], ("link", "set", "dev", probe.DEV, "down"))
        self.assertFalse(any("default" in call for call in calls))

    def test_existing_interface_and_route_untouched(self):
        with patch.object(probe, "ip", return_value=b'[{"flags":["UP"]}]') as ip:
            with self.assertRaises(ValueError), probe.temporary_link(SRC):
                self.fail()
            self.assertEqual(ip.call_count, 1)
        with patch.object(probe, "ip", side_effect=[
                b'[{"dev":"wlan0","gateway":"10.2.3.1"}]', b"occupied"]) as ip:
            with self.assertRaises(ValueError), probe.host_route(SRC, DNS):
                self.fail()
            self.assertEqual(ip.call_count, 2)

    def test_dns_ok_does_not_mask_tls_timeout(self):
        stream = MagicMock()
        info = bytearray(160)
        struct.pack_into("=I", info, 24, 2)
        struct.pack_into("=I", info, 100, 5)
        stream.dup.return_value.__enter__.return_value.getsockopt.return_value = info
        with patch.object(probe, "host_route", side_effect=lambda *_: nullcontext()), \
                patch.object(probe, "resolve", return_value="1.2.3.4"), \
                patch.object(probe, "connect", return_value=nullcontext(stream)), \
                patch.object(ssl, "create_default_context") as tls:
            tls.return_value.wrap_socket.side_effect = TimeoutError
            result = probe.site(SRC, DNS, HOST)
            tls.return_value.wrap_socket.assert_called_once_with(stream, server_hostname=HOST)
        self.assertTrue(result["dns_tcp"] and result["dns_udp"])
        self.assertEqual(result["phase"], "tls")
        self.assertEqual((result["unacked"], result["retrans"], result["rx_data_segments"]),
                         (2, 5, 0))

    def test_detects_only_exact_redirect_and_does_not_follow_it(self):
        for location, expected in [
                (b"https://personal.mts.ru/internet", True),
                (b"https://personal.mts.ru/internet/", True),
                (b"https://personal.mts.ru.invalid/internet", False),
                (b"https://personal.mts.ru/internet?other", False)]:
            stream = MagicMock()
            reader = stream.makefile.return_value.__enter__.return_value
            reader.readline.side_effect = [b"HTTP/1.1 302 Found\r\n",
                                           b"location: " + location + b"\r\n"]
            result = {}
            with patch.object(probe, "connect", return_value=nullcontext(stream)) as connect:
                probe.detect_portal(SRC, DNS, HOST, result)
                connect.assert_called_once_with(SRC, DNS, 80)
            self.assertEqual(result["phase"] == "mts_redirect", expected)
            self.assertNotIn("personal", json.dumps(result))

    def test_operator_only_not_public_internet(self):
        def state(phase):
            return {"phase": phase}

        for phases, expected in [
                (["verified", "verified"], "external_https"),
                (["verified", "tls"], "partial_https"),
                (["tls", "tls", "mts_redirect", "dns"], "unverified"),
                (["tls", "tls", "mts_redirect", "mts_redirect", "verified"], "mts_redirect")]:
            with patch.object(probe, "site", side_effect=list(map(state, phases))) as site:
                result = probe.diagnose(SRC, DNS)
                self.assertEqual(result["access"], expected)
                self.assertEqual(site.call_count, len(phases))

    def test_only_real_http_status_counts(self):
        for status, expected in [(b"HTTP/1.1 200 OK\r\n", True), (b"HTTP/1.1 500 Error\r\n", False),
                                 (b"200\r\n", False)]:
            with patch.object(probe, "host_route", side_effect=lambda *_: nullcontext()), \
                    patch.object(probe, "resolve", return_value="1.2.3.4"), \
                    patch.object(probe, "connect", return_value=nullcontext(MagicMock())) as conn, \
                    patch.object(ssl, "create_default_context") as tls:
                stream = conn.return_value.__enter__()
                stream.dup.return_value.__enter__.return_value.getsockopt.return_value = bytes(160)
                secured = tls.return_value.wrap_socket.return_value.__enter__.return_value
                secured.makefile.return_value.__enter__.return_value.readline.return_value = status
                result = probe.site(SRC, DNS, HOST)
                self.assertEqual(result["phase"] == "verified", expected)


if __name__ == "__main__":
    unittest.main()
