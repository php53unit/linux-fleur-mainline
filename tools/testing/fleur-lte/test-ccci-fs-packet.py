#!/usr/bin/env python3
"""Проверка кодека полезной нагрузки CCCI FS."""
import struct
import unittest
import ccci_fs_packet as fs


class PacketTest(unittest.TestCase):
    def test_layout(self):
        packet = bytes.fromhex(
            "01100000 02000000 03000000 61626300 04000000 01000000")
        self.assertEqual(fs.decode(packet), (0x1001, (b"abc", b"\x01\0\0\0")))
        self.assertEqual(fs.encode(0x1001, (b"abc", b"\x01\0\0\0")), packet)

    def test_response(self):
        packet = fs.encode(0x1001, [struct.pack("<i", -1)], response=True)
        self.assertEqual(fs.decode(packet), (0xffff1001, (b"\xff" * 4,)))

    def test_invalid(self):
        for packet in (b"", struct.pack("<II", 1, 7),
                       struct.pack("<III", 1, 1, 0xffffffff),
                       struct.pack("<III", 1, 1, 1) + b"x",
                       struct.pack("<II", 1, 0) + b"x"):
            with self.assertRaises(ValueError):
                fs.decode(packet)
        with self.assertRaises(ValueError):
            fs.encode(1, [bytes(fs.MAX_SIZE)])


if __name__ == "__main__":
    unittest.main()
