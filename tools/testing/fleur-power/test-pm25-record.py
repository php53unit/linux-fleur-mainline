#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверка декодера по реальным кадрам из test-psci25.sh и модели IPANIC."""
from pathlib import Path
import runpy
import struct
import sys
import unittest

reader = runpy.run_path(str(Path(__file__).with_name("pm25_record.py")))
serial = reader["serial"]
read_expdb = reader["read_expdb"]
TAG = 0xb731


def snapshot(word):
    # Синтетический раздел не содержит журнала телефона.
    image = bytearray(10240 + 917504)
    struct.pack_into("<7I", image, 0, 0xaee0dead, 17, 4144, 0, 0, 4096, 38797312)
    for off, name, start, size in ((48, b"SYS_RAMCONSOLE_RAW", 8192, 2048),
                                   (112, b"SYS_PSTORE_RAW", 10240, 917504)):
        struct.pack_into("<6IQ32s", image, off, 0, 1, start, size, size, 0, 0, name)
    struct.pack_into("<16I", image, 8192, 0x43474244, 64, 128, 16, 192, 256, 64,
                     0, 0, 0, 2048, 320, 0, 0, 0, 0)
    struct.pack_into("<I", image, 8192 + 700, word)
    struct.pack_into("<I", image, 8192 + 804, word ^ 0xffffffff if word else 0)
    return image


class Recovery(unittest.TestCase):
    def test_reset(self):
        self.assertEqual(serial(self.reset, TAG), [("psci_call", 0)])
        self.assertEqual(serial(self.resume_reset, TAG), [("psci_call", 0), ("psci_return", 0)])
        self.assertEqual(serial(self.reject, TAG)[1:3],
                         [("psci_reject", -1), ("psci_return", -95)])
        self.assertEqual(serial(self.success, TAG)[-2:], [("psci_return", 0), ("end", 0)])

    def test_steps(self):
        # Даже для промежуточных этапов сверяем номера с заголовком ядра.
        header = (Path(__file__).resolve().parents[3] / "drivers/soc/mediatek/miel-rr.h")
        steps = header.read_text(encoding="utf-8").split("miel_rr_steps[] = {")[1].split("};")[0]
        self.assertEqual([s.strip().strip('"') for s in steps.strip().rstrip(",").split(",")],
                         reader["STEPS"])

    def test_serial_corruption(self):
        for i in range(len(self.reset)):
            with self.assertRaises(ValueError):
                serial(self.reset[:i], TAG)
            for bit in range(8):
                data = bytearray(self.reset)
                data[i] ^= 1 << bit
                with self.assertRaises(ValueError):
                    serial(data, TAG)
        with self.assertRaises(ValueError):
            serial(self.reset, TAG + 1)
        with self.assertRaises(ValueError):
            serial(self.reject[:-1], TAG)

    def read(self, image, tag=TAG):
        return read_expdb(lambda start, size: image[start:start+size], tag)

    def test_loader(self):
        for data in (self.reset, self.reject, self.success):
            for i, (step, rc) in enumerate(serial(data, TAG)):
                word, = struct.unpack_from("<I", data, 16*i + 4)
                self.assertEqual(self.read(snapshot(word)), ((step, 1, rc), 0))
        self.assertEqual(self.read(snapshot(0x9c31d600), 0x9c31), (("end", 0, 0), 0))

    def test_empty_or_unrelated(self):
        image = snapshot(0)
        self.assertEqual(self.read(image), (None, 0))
        marker = b"PM25 psci_call -1 0\n"
        image[10800:10800+len(marker)] = marker
        self.assertEqual(self.read(image), (None, 1))
        with self.assertRaises(ValueError):
            self.read(snapshot(0x9c31f600))

    def test_invalid(self):
        for word in (0xb731ff00, 0xb7310c00, 0x0000ec00):
            with self.assertRaises(ValueError):
                self.read(snapshot(word))
        for pos in (0, 4, 8, 20, 24, 52, 56, 60, 68, 80, 120, 144,
                    8192, 8236, 8192 + 700, 8192 + 804):
            image = snapshot(0xb731ec00)
            image[pos] ^= 1
            with self.assertRaises(ValueError):
                self.read(image)
        with self.assertRaises(ValueError):
            self.read(snapshot(0)[:-1])

    def test_changed(self):
        image = snapshot(0xb731ec00)

        def changing(pos, size):
            data = image[pos:pos+size]
            if pos == 8192:
                image[pos+700] ^= 1
            return data

        with self.assertRaises(ValueError):
            read_expdb(changing, TAG)


if __name__ == "__main__":
    directory = Path(sys.argv.pop(1))
    Recovery.reset = (directory / "reset.bin").read_bytes()
    Recovery.resume_reset = (directory / "resume_reset.bin").read_bytes()
    Recovery.reject = (directory / "reject.bin").read_bytes()
    Recovery.success = (directory / "return.bin").read_bytes()
    unittest.main()
