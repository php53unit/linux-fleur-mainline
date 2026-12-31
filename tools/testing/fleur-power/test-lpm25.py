#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Приём PML1 из QEMU и с псевдотерминала ПК без физического UART."""
import binascii
import os
from pathlib import Path
import pty
import runpy
import struct
import subprocess
import sys
import termios
import time
import unittest

reader = Path(__file__).with_name("lpm25.py")
api = runpy.run_path(str(reader))
tag = 0x18ab


class Trace(unittest.TestCase):
    def test_order(self):
        data = list(api["records"](frames, tag))
        self.assertEqual(len(data), 18)
        self.assertTrue(all(rc == 0 for step, cpu, rc in data))
        self.assertEqual(data[0][0], "ready")
        self.assertEqual(data[1:8], [("enter", cpu, 0) for cpu in range(7)])
        self.assertEqual(data[8:10], [("last", 7, 0), ("first", 3, 0)])
        self.assertEqual(data[10:17], [("leave", cpu, 0) for cpu in (4, 5, 6, 7, 0, 1, 2)])
        self.assertEqual(data[17][0], "done")

    def test_reject(self):
        first = frames.read_bytes()[:16]
        decode = api["decode"]
        for n in range(16):
            with self.assertRaises(ValueError):
                decode(first[:n], tag)
            for bit in range(8):
                bad = bytearray(first)
                bad[n] ^= 1 << bit
                with self.assertRaises(ValueError):
                    decode(bad, tag)
        with self.assertRaises(ValueError):
            decode(first, tag + 1)
        for code, cpu in ((1, 8), (0, 1), (11, 0), (9, 0)):
            prefix = struct.pack("<4sHBBi", b"PML1", tag, code, cpu, -95)
            frame = prefix + struct.pack("<I", binascii.crc32(prefix))
            if (code, cpu) == (9, 0):
                self.assertEqual(decode(frame, tag), ("system_reject", 0, -95))
            else:
                with self.assertRaises(ValueError):
                    decode(frame, tag)

    def test_terminal(self):
        parent, child = pty.openpty()
        try:
            saved = termios.tcgetattr(child)
            cmd = [sys.executable, "-IB", str(reader), "--port", os.ttyname(child),
                   "--tag", "18ab", "--seconds", "1"]
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
                limit = time.monotonic() + 3
                while termios.tcgetattr(child)[4] != termios.B921600:
                    self.assertLess(time.monotonic(), limit)
                    time.sleep(0.005)
                data = frames.read_bytes()
                os.write(parent, b"unrelated console text\r\n" + data[:7])
                time.sleep(0.02)
                os.write(parent, data[7:] + data[:11])
                out, err = p.communicate(timeout=4)
                self.assertEqual(p.returncode, 1)
                self.assertIn(b"PML1_INVALID", err)
                self.assertEqual(len(out.splitlines()), 18)
                self.assertNotIn(b"unrelated", out + err)
            self.assertEqual(termios.tcgetattr(child), saved)
        finally:
            os.close(parent)
            os.close(child)


if __name__ == "__main__":
    frames = Path(sys.argv.pop(1))
    unittest.main()
