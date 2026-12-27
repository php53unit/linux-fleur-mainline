#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import epo425 as e

HOUR = 410400


def record(hour, prn):
    row = hour.to_bytes(3, 'little') + bytes([prn]) + bytes(67)
    return row + bytes([e.reduce(e.xor, row)])


def sample(name):
    if name in ('QGA', 'QBD2'):
        marker, first = (254, 101) if name == 'QGA' else (255, 201)
        return record(1, marker) + record(HOUR, first) + record(HOUR, first+3)
    return b''.join(record(HOUR + 6*i, p) for i in range(12 if name == 'EPO_GR_3_1' else 1)
                    for p in e.GPS_GLONASS)


class Epo(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        for attr, value in [('GPS', self.folder), ('active', lambda: True)]:
            mock = patch.object(e, attr, value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_payloads(self):
        for name in e.FILES:
            d = sample(name)
            self.assertTrue(e.valid(name, d, HOUR))
            for bad in [b'', d[:-1], d[:71] + bytes([d[71]^1]) + d[72:],
                        d[:72] + d[:72] + d[144:], d[:72]+record(HOUR+1,d[75])+d[144:]]:
                self.assertFalse(e.valid(name, bad, HOUR))
            self.assertFalse(e.valid(name, d, HOUR-1))
            self.assertFalse(e.valid(name, d, HOUR+(72 if name == 'EPO_GR_3_1' else 6)))

    def test_vendor_hash(self):
        d = sample('QG_R')
        md5 = hashlib.md5(d, usedforsecurity=False).hexdigest().upper().encode()
        with patch.object(e, 'fetch', side_effect=[md5+b' \0 \0\n', d, b'0'*32, d]):
            self.assertEqual(e.download('QG_R', 'host', [], HOUR), d)
            with self.assertRaises(ValueError):
                e.download('QG_R', 'host', [], HOUR)

    def test_dns(self):
        request = struct.pack('!6H', 17, 256, 1, 0, 0, 0) + b'\x01a\0\0\1\0\1'
        reply = struct.pack('!6H', 17, 0x8180, 1, 1, 0, 0) + request[12:] + b'\xc0\x0c' + struct.pack('!HHIH',1,1,1,4)
        self.assertEqual(e.answer(request, reply + b'\x01'*4), '1.1.1.1')
        for bad in (b'', reply, reply+b'\x7f\0\0\1', b'!!'+reply[2:]+b'\x01'*4):
            with self.assertRaises(ValueError):
                e.answer(request, bad)

    def test_cache_and_rejection(self):
        now = HOUR*3600+e.EPOCH
        with patch.object(e.time, 'time', return_value=now), patch.object(e, 'download', side_effect=lambda n,*_:sample(n)) as get:
            e.update(None)
            for name, file in e.FILES.items():
                p = self.folder/file
                self.assertEqual(p.read_bytes(), sample(name))
                self.assertEqual(p.stat().st_mode & 0o777, 0o600)
                os.utime(p, (now, now))
            e.update(None)
            self.assertEqual(get.call_count, 4)
        with patch.object(e.time, 'time', return_value=now+86400), patch.object(e, 'download', side_effect=ValueError):
            with self.assertRaises(SystemExit):
                e.update(None)
            for name, file in e.FILES.items():
                self.assertEqual((self.folder/file).read_bytes(), sample(name))

    def test_partial_failure(self):
        def get(name, *args):
            if name == 'EPO_GR_3_1':
                raise ValueError
            if name == 'QG_R':
                raise e.subprocess.CalledProcessError(22, 'curl')
            return sample(name)
        with patch.object(e, 'download', side_effect=get):
            with self.assertRaises(SystemExit):
                e.update(None)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ['QEPO_BD.DAT', 'QEPO_GA.DAT'])

    def test_fallback(self):
        def get(name, host, route, hour):
            if not route:
                raise OSError
            return sample(name)
        with patch.object(e, 'download', side_effect=get), \
                patch.object(e, 'cellular_route', return_value=['--interface', 'if!ccmni2']) as fallback:
            e.update(('ccmni2', '192.0.2.1'))
            fallback.assert_called_once_with(e.HOSTS[0], ('ccmni2', '192.0.2.1'))
        self.assertEqual(len(list(self.folder.iterdir())), 4)

    def test_off_and_link(self):
        p = self.folder/'EPO.DAT'
        p.symlink_to(self.folder/'unknown')
        with patch.object(e, 'download') as get:
            with patch.object(e, 'active', return_value=False):
                e.update(None)
                with self.assertRaises(InterruptedError):
                    e.replace(p, b'data')
            with self.assertRaises(OSError):
                e.update(None)
            self.assertTrue(p.is_symlink())
            get.assert_not_called()


if __name__ == '__main__':
    unittest.main()
