#!/usr/bin/env python3
"""Проверка запроса P89 к RPC без чтения NVRAM и без запуска MD1."""
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import socket
import struct
import unittest
from unittest.mock import patch

import ccci_fs_packet as packet

spec = importlib.util.spec_from_file_location(
    "rpc", Path(__file__).with_name("fleur-ccci-rpc-service.py"))
rpc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rpc)

BOARD = b"xiaomi,miel\0xiaomi,fleur\0mediatek,mt6781\0"
BOOT = (b"androidboot.hwname=miel androidboot.product.hardware.sku=miel "
        b"androidboot.product.vendor.sku=miel androidboot.hwlevel=MP")
PROPS = rpc.board_properties(BOARD, BOOT, BOOT + b"\0")
# CCCI v6, RX 32, номер 23, слот 0, запрос с терминатором.
QUERY = bytes.fromhex("00000000 30000000 20001780 00000000 0f400000 01000000 12000000") + (
    b"ro.product.device\0\0\0")
ANSWER = bytes.fromhex("00000000 2c000000 21001780 00000000 0f40ffff 02000000 "
                       "04000000 04000000 05000000") + b"miel\0\0\0\0"


def request(*args, op=0x400f, index=1):
    payload = packet.encode(op, args)
    return struct.pack("<4I", 10, 16 + len(payload), 32, index) + payload


class RpcTest(unittest.TestCase):
    def test_query_23(self):
        self.assertEqual(rpc.reply(QUERY, PROPS), (ANSWER, "device"))

    def test_other_slot_and_lengths(self):
        for key, expected in [(rpc.LEVEL, b"MP"), (rpc.VENDOR_DEVICE, b"miel")]:
            response, kind = rpc.reply(request(key + b"\0"), PROPS)
            self.assertEqual(rpc.HEADER.unpack_from(response), (10, len(response), 33, 1))
            self.assertEqual(packet.decode(response[16:]),
                             (0xffff400f, (struct.pack("<I", len(expected)), expected+b"\0")))

    def test_hwlevel_from_loader(self):
        boot = BOOT.replace(b"MP", b"3.1")
        props = rpc.board_properties(BOARD, boot, boot)
        self.assertEqual(props[rpc.LEVEL], b"3.1")

    def test_inconsistent_board(self):
        for boot in (BOOT.replace(b"hwname=miel", b"hwname=fleur"),
                     BOOT + b" androidboot.hwlevel=MP", BOOT.replace(b"MP", b""),
                     BOOT.replace(b"MP", b"MP/1"), BOOT.replace(b"sku=miel", b"sku=fleur")):
            with self.assertRaises(ValueError):
                rpc.board_properties(BOARD, boot, boot)
        with self.assertRaises(ValueError):
            rpc.board_properties(BOARD, BOOT, BOOT.replace(b"MP", b"3.1"))
        with self.assertRaises(ValueError):
            rpc.board_properties(b"xiaomi,fleur\0mediatek,mt6781", BOOT, BOOT)

    def test_missing_property(self):
        answer, kind = rpc.reply(request(b"other.property"), dict(PROPS, extra=b"unused"))
        self.assertEqual(kind, "absent")
        self.assertEqual(packet.decode(answer[16:]), (0xffff400f, (bytes(4), bytes(1))))

    def test_frame_errors(self):
        for bad in (b"", QUERY[:-1], QUERY+b"\0", request(b"bad\0name"),
                    request(b"a"*92), request(b"../file"), request(b""),
                    request(rpc.LEVEL, op=0x4010), request(rpc.LEVEL, index=2),
                    request(), request(rpc.DEVICE, rpc.LEVEL),
                    request(rpc.DEVICE, op=0xffff400f)):
            with self.assertRaises(ValueError):
                rpc.reply(bad, PROPS)
        for idx, value in ((0, 0x80000000), (2, 33), (5, 9), (6, 8192)):
            bad = bytearray(QUERY)
            struct.pack_into("<I", bad, 4*idx, value)
            with self.assertRaises(ValueError):
                rpc.reply(bad, PROPS)

    def test_response_limit(self):
        with self.assertRaises(ValueError):
            rpc.reply(QUERY, {rpc.DEVICE: b"a"*32})

    def test_transport(self):
        client, server = socket.socketpair(type=socket.SOCK_SEQPACKET)
        log = io.StringIO()
        with client, server, redirect_stdout(log):
            client.settimeout(2)
            client.send(QUERY)
            client.send(request(rpc.LEVEL + b"\0"))
            client.send(request(b"unlisted.property"))
            client.shutdown(socket.SHUT_WR)
            with self.assertRaisesRegex(RuntimeError, "порт RPC закрыт"):
                rpc.serve_fd(server.fileno(), PROPS)
            self.assertEqual(client.recv(100), ANSWER)
            self.assertEqual(packet.decode(client.recv(100)[16:])[1][1], b"MP\0")
            self.assertEqual(packet.decode(client.recv(100)[16:])[1][0], bytes(4))
        self.assertIn("seq=23 property=device tx=44", log.getvalue())
        for value in ("miel", "MP", "unlisted.property"):
            self.assertNotIn(value, log.getvalue())

    def test_short_write(self):
        with patch.object(rpc.os, "read", return_value=QUERY), \
                patch.object(rpc.os, "write", return_value=1), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "неполная"):
                rpc.serve_fd(-1, PROPS)


if __name__ == "__main__":
    unittest.main()
