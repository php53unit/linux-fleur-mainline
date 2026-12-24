#!/usr/bin/env python3
"""Проверить разбор заголовка FS без чтения полезной нагрузки."""
import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location(
    "inspect_fs", Path(__file__).with_name("fleur-ccci-fs-inspect.py"))
inspect_fs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspect_fs)


class HeaderTest(unittest.TestCase):
    def test_valid(self):
        header = struct.pack("<4I", 0, 44, 0x8000000e, 7)
        self.assertEqual(inspect_fs.parse_header(header), (44, 7))

    def test_legacy_candidate(self):
        self.assertTrue(inspect_fs.legacy_candidate(
            struct.pack("<4I", 0x40000000, 16388, 14, 4)))
        for address, size, index in ((0, 8, 0), (1, 3, 0),
                                     (1, 16389, 0), (1, 8, 5)):
            self.assertFalse(inspect_fs.legacy_candidate(
                struct.pack("<4I", address, size, 14, index)))

    def test_flags(self):
        header = struct.pack("<4I", 0xc0000000, 44, 14, 4)
        self.assertEqual(inspect_fs.header_flags(header), (True, True, 44, 4))
        with self.assertRaises(ValueError):
            inspect_fs.header_flags(b"")

    def test_invalid(self):
        for header in (b"", struct.pack("<4I", 0, 44, 15, 0)):
            with self.assertRaises(ValueError):
                inspect_fs.parse_header(header)


if __name__ == "__main__":
    unittest.main()
