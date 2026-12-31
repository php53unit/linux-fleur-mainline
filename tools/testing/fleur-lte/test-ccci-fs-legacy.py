#!/usr/bin/env python3
"""Проверить модель старого транспорта FS без обращения к устройству."""
import unittest
import ccci_fs_legacy as fs


class LegacyTransportTest(unittest.TestCase):
    def test_request_and_response(self):
        base = 0x40000000
        header = fs.HEADER.pack(base + 2 * fs.BUFFER_SIZE, 44, 0x8000000e, 2)
        self.assertEqual(fs.decode_request(header, base), (2, 40))
        response = fs.encode_response(base, 2, 40)
        self.assertEqual(fs.HEADER.unpack(response),
                         (base + 2 * fs.BUFFER_SIZE, 44, 15, 2))

    def test_reject_invalid(self):
        base = 0x40000000
        for fields in ((base, 3, 14, 0), (base, 4, 15, 0),
                       (base, fs.BUFFER_SIZE + 1, 14, 0),
                       (base, 4, 14, 1), (base, 4, 14, 5)):
            with self.assertRaises(ValueError):
                fs.decode_request(fs.HEADER.pack(*fields), base)
        for length in (-1, fs.MAX_PAYLOAD + 1):
            with self.assertRaises(ValueError):
                fs.encode_response(base, 0, length)
        with self.assertRaises(ValueError):
            fs.buffer_address(0xfffffff0, 0)


if __name__ == "__main__":
    unittest.main()
