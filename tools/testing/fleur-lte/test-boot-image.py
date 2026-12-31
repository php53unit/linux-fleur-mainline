#!/usr/bin/env python3
"""Проверка разбора boot v2 без обращения к телефону."""
import gzip
import importlib.util
import struct
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("boot_check", Path(__file__).with_name("check-boot-image.py"))
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def image(release):
    kernel = gzip.compress(b"Linux version " + release + b" test", mtime=0)
    ram, dt, page = b"ram", b"dt", 2048
    header = bytearray(page)
    header[:8] = b"ANDROID!"
    struct.pack_into("<10I", header, 8, len(kernel), 0, len(ram), 0, 0, 0, 0, page, 2, 0)
    struct.pack_into("<I", header, 1648, len(dt))
    pad = lambda value: value.ljust((len(value) + page - 1) // page * page, b"\0")
    return bytes(header) + pad(kernel) + pad(ram) + pad(dt)


class BootImageTest(unittest.TestCase):
    def test_release_and_payload(self):
        self.assertEqual(check.unpack(image(b"6.16.4-fleur")), ("6.16.4-fleur", b"ram", b"dt"))
        self.assertNotEqual(check.unpack(image(b"6.16.4-fleur+"))[0], "6.16.4-fleur")

    def test_truncated(self):
        with self.assertRaises(ValueError):
            check.unpack(image(b"test")[:2048])

    def test_invalid_header(self):
        with self.assertRaises(ValueError):
            check.unpack(b"not a boot image")


if __name__ == "__main__":
    unittest.main()
