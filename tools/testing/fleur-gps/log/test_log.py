#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
import io
import multiprocessing
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import log


def decode(data):
    return subprocess.check_output(['zstd', '-qdc'], input=data)


POINT = b'0130.000123,S,00215.001234,E'
GGA = b'$GNGGA,120000,' + POINT + b',1,08,0.8,10,M,0,M,,'
RMC = b'$GPRMC,120000,A,' + POINT + b',1.2,1.5,130425,,,A'
MISSING = b'$GNGGA,120001,,,,,0,00,99,,,,,,'
PAIR = ((-10000, 0, 1), (2, 3, 2147483647))


class Tests(unittest.TestCase):
    def test_roundtrip(self):
        b = log.Block(10000)
        for i, sample in enumerate([PAIR, PAIR, (None, PAIR[1]), (PAIR[0], None),
                                    (None, None), PAIR]):
            b.axes(10000+i*20000000, sample)
        packets = [GGA, RMC, GGA, MISSING, GGA, GGA.replace(b'123,S', b'124,S')]
        for i, p in enumerate(packets):
            self.assertEqual(b.gps(200000000+i*100000, p+b'*00'), p != MISSING)
        self.assertEqual(b.data.count(POINT), 2)
        result = list(log.rows(io.BytesIO(decode(b.encode()))))
        self.assertEqual([r[2] for r in result[:6]], list('I=WA-I'))
        self.assertEqual(result[1][3:9], list(sum(PAIR, ())))
        self.assertEqual(result[2][6:9], list(PAIR[1]))
        self.assertEqual(result[3][3:6], list(PAIR[0]))
        self.assertEqual(result[5][1], 100010000)
        self.assertEqual([r[-1].encode() for r in result[6:]], packets)

    def test_gap_and_boundary(self):
        b = log.Block(9000)
        self.assertFalse(b.gps(9000, b'bad'))
        self.assertTrue(b.gps(10000, GGA+b'*00'))
        b.gap(11000)
        b.gps(12000, GGA+b'*00')
        self.assertEqual(b.data.count(POINT), 2)
        other = log.Block(15000)
        other.gps(14000, GGA+b'*00')
        result = list(log.rows(io.BytesIO(decode(b.encode()+other.encode()))))
        self.assertEqual(result[-1][1], 14000)
        self.assertEqual(result[-1][-1].encode(), GGA)

    def test_damage(self):
        b = log.Block(1000)
        b.axes(1000, PAIR)
        encoded = decode(b.encode())
        for bad in (encoded[:-1], encoded[:-1]+b'\x00'):
            stream = log.rows(io.BytesIO(encoded+bad))
            self.assertEqual(next(stream)[2], 'I')
            with self.assertRaises(ValueError):
                next(stream)

    def test_no_space(self):
        with patch.object(log, 'RESERVE', 1 << 62), self.assertRaises(OSError):
            log.Recording('.')

    def test_no_iio(self):
        with tempfile.TemporaryDirectory() as d, patch.object(log, 'IIO', Path(d)):
            m = log.Motion()
            self.assertEqual(m.read(log.now()), (None, None))

    def test_restore(self):
        with tempfile.TemporaryDirectory() as d, socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as s:
            root = Path(d)
            flag = root/'enabled'
            addr = d+'/control'
            s.bind(addr)
            s.listen()

            def session(commands, *, full=False, manual=False):
                with patch.object(log, 'IIO', root), patch.object(log, 'FEED', d+'/feed'), \
                        patch.object(log, 'GPS', d+'/gps'), patch.object(log, 'RESERVE', 1 << 62 if full else 0):
                    def run():
                        if not manual:
                            # Восстановление не должно управлять приёмником.
                            log.request = lambda *args: self.fail('GPS request')
                        log.serve(s, root)

                    proc = multiprocessing.get_context('fork').Process(target=run)
                    proc.start()
                    try:
                        for op, expected in commands:
                            self.assertIn(log.request(addr, op, 2), expected)
                        time.sleep(.08)
                    finally:
                        proc.terminate()
                        proc.join(3)
                    self.assertEqual(proc.exitcode, 0)

            off = (b'status', (b'off',))
            active = (b'status', (b'imu', b'wait'))
            session([off, (b'on', (b'wait',))], manual=True)
            self.assertTrue(log.enabled(root))
            self.assertEqual(flag.stat().st_mode & 0o777, 0o600)
            first, = root.glob('*.zst')
            original = first.read_bytes()
            session([(b'status', (b'full',))], full=True)
            self.assertEqual(list(root.glob('*.zst')), [first])
            session([active])
            self.assertEqual(len(list(root.glob('*.zst'))), 2)
            self.assertEqual(first.read_bytes(), original)
            session([active, (b'off', (b'off',)), off])
            self.assertFalse(flag.exists())
            session([off])
            for bad in (b'', b'1', b'1\n0', b'0\n'):
                flag.write_bytes(bad)
                session([off])
            flag.unlink()
            session([(b'on', (b'full',))], full=True)
            self.assertFalse(flag.exists())

    def test_flag_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with patch.object(log.os, 'replace', side_effect=OSError), self.assertRaises(OSError):
                log.remember(root, True)
            self.assertEqual(list(root.iterdir()), [])
            (root/'target').write_bytes(b'1\n')
            (root/'enabled').symlink_to(root/'target')
            self.assertFalse(log.enabled(root))
            log.remember(root, False)
            self.assertEqual((root/'target').read_bytes(), b'1\n')

    def test_control(self):
        with tempfile.TemporaryDirectory() as d, socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as s:
            addr = d+'/control'
            s.bind(addr)
            s.listen()
            with patch.object(log, 'IIO', Path(d)), patch.object(log, 'FEED', d+'/feed'), \
                    patch.object(log, 'GPS', d+'/gps'), patch.object(log, 'RESERVE', 0):
                proc = multiprocessing.get_context('fork').Process(target=log.serve, args=(s, Path(d)))
                proc.start()
                def ask(op):
                    return log.request(addr, op, 1)
                try:
                    self.assertEqual(ask(b'status'), b'off')
                    self.assertEqual(ask(b'bad'), b'error')
                    self.assertEqual(ask(b'on'), b'wait')
                    time.sleep(.12)
                    self.assertEqual(ask(b'on'), b'imu')
                    self.assertEqual(ask(b'off'), b'off')
                    self.assertEqual(ask(b'status'), b'off')
                    archive, = Path(d).glob('*.zst')
                    self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
                    results = list(log.rows(io.BytesIO(decode(archive.read_bytes()))))
                    self.assertGreater(len(results), 2)
                    self.assertEqual({r[2] for r in results}, {'-'})
                finally:
                    proc.terminate()
                    proc.join(3)
                self.assertEqual(proc.exitcode, 0)


if __name__ == '__main__':
    unittest.main()
