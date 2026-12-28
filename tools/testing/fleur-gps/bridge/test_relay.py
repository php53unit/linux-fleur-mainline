#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
import multiprocessing
import os
import socket
import struct
import time
import unittest
from unittest.mock import patch
from functools import reduce
from operator import xor
from tempfile import TemporaryDirectory
from pathlib import Path

from relay import relay, frame, Snapshot, position


def nmea(text):
    return b'$%s*%02X\r\n' % (text, reduce(xor, text, 0))


class TestRelay(unittest.TestCase):
    def test_filters(self):
        for tag in (b'GNGGA', b'GPGGA', b'GNRMC', b'GPRMC'):
            packet = nmea(tag + b',,,,,,0,,,')
            self.assertEqual(frame(packet[:-1]), packet)
            self.assertIsNone(frame(packet[:-4] + b'XY'))
            wrong = b'00' if packet[-4:-2] != b'00' else b'01'
            self.assertIsNone(frame(packet[:-4] + wrong))
        for text in (b'GNGSV,1', b'GNRMC,$foo', b'GPGGA,*', b'GNRMC,' + b'1'*130, b'GNRMC,\x00'):
            self.assertIsNone(frame(nmea(text)[:-1]))

    def socket_pair(self, bad=False):
        path = TemporaryDirectory()
        self.addCleanup(path.cleanup)
        servers, users, clients = {}, {}, {}
        for name in ('android', 'geoclue'):
            address = path.name + '/' + name
            servers[name] = sock = socket.socket(socket.AF_UNIX)
            self.addCleanup(sock.close)
            sock.bind(address)
            sock.listen()
            users[name] = os.getuid() + int(bad and name == 'android')
            clients[name] = c = socket.socket(socket.AF_UNIX)
            self.addCleanup(c.close)
            c.settimeout(1)
            c.connect(address)
        self.log_path = path.name + '/log'
        servers['log'] = sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(sock.close)
        sock.bind(self.log_path)
        sock.listen()
        users['log'] = os.getuid() + int(bad)
        self.state_path = path.name + '/state'
        servers['state'] = sock = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.addCleanup(sock.close)
        sock.bind(self.state_path)
        sock.listen()
        users['state'] = os.getuid() + int(bad)
        task = multiprocessing.get_context('fork').Process(target=relay, args=(servers, users), daemon=True)
        task.start()
        self.addCleanup(task.join, 2)
        self.addCleanup(task.terminate)
        return clients['android'], clients['geoclue']

    def snapshot(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as reader:
            reader.settimeout(1)
            reader.connect(self.state_path)
            return reader.recv(128)

    def test_fix(self):
        data = nmea(b'GNGGA,080000,0130.000,S,00215.000,E,1,07,0.7,10,M,,M,,')
        self.assertIsNone(position(data.replace(b'07', b'08')))
        s = Snapshot()
        s.update(data)
        self.assertEqual(s.view().split()[2:], [b'-1.500000', b'2.250000', b'7'])
        s.stamp -= 8
        s.update(nmea(b'GPRMC,080000,V,,,,'))
        self.assertEqual(len(s.view().split()), 2)
        s.update(data)
        s.update(nmea(b'GNGGA,,,,,,0,,,'))
        self.assertEqual(len(s.view().split()), 2)

    def test_first_position(self):
        with TemporaryDirectory() as d:
            s = Snapshot(d)
            p = Path(d) / 'fix'
            started = int(p.read_text().split()[0])
            s.update(nmea(b'GNGGA,,,,,,0,,,'))
            self.assertEqual(p.read_text().split()[1:], ['0', '0', '0'])
            for count in (5, 11, 7):
                s.update(nmea(b'GNGGA,080000,0130.000,S,00215.000,E,1,%02d,0.7,10,M,,M,,' % count))
            s.update(nmea(b'GNGGA,,,,,,0,,,'))
            begin, first, used, peak = map(int, p.read_text().split())
            self.assertEqual((begin, used, peak), (started, 5, 11))
            self.assertGreaterEqual(first, begin)
            Snapshot(d)
            self.assertEqual(p.read_text().split()[1:], ['0', '0', '0'])

    def test_clock_and_elapsed(self):
        packet = nmea(b'GNGGA,080000,0130.000,S,00215.000,E,1,07,0.7,10,M,,,')
        with TemporaryDirectory() as d, patch('relay.Timing.now') as now, patch('relay.time.time') as wall:
            now.return_value = 5000
            s = Snapshot(d)
            now.return_value = 7200
            self.assertEqual(s.view(), b'on 0 | 2200 0')
            now.return_value = 398676
            wall.return_value = 1798279292.1
            s.update(packet)
            self.assertTrue(s.view().endswith(b' 7 | 393676 1798279292'))
            wall.return_value += 3600
            now.return_value += 30000
            s.update(nmea(b'GNGGA,,,,,,0,,,'))
            self.assertEqual(s.view().split()[2:], [b'|', b'393676', b'1798279292'])
            s.update(packet)
            self.assertTrue(s.view().endswith(b' 7 | 393676 1798279292'))
            self.assertEqual(Snapshot(d).view(), b'on 0 | 0 0')

    def test_shared(self):
        a, b = self.socket_pair()
        data = nmea(b'GPGGA,080000,0130.000,S,00215.000,E,1,07,0.7,10,M,,M,,')
        a.sendall(data[:4])
        a.sendall(data[4:])
        self.assertEqual(b.recv(len(data), socket.MSG_WAITALL), data)
        self.assertEqual(self.snapshot().split(), [b'on', str(len(data)).encode(),
                                                    b'-1.500000', b'2.250000', b'7'])
        # После fork дескриптор клиента есть и у процесса модели.
        a.shutdown(socket.SHUT_RDWR)
        a.close()
        for _ in range(50):
            if self.snapshot() == b'off 0':
                break
            time.sleep(.01)
        self.assertEqual(self.snapshot(), b'off 0')

    def test_peer(self):
        a, _ = self.socket_pair(True)
        self.assertEqual(a.recv(8), b'')
        self.assertEqual(self.snapshot(), b'')

    def test_log(self):
        a, b = self.socket_pair()
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as log:
            log.settimeout(1)
            log.connect(self.log_path)
            self.snapshot()
            before = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
            packets = [nmea(b'GNGGA,,,,,,0,,,'), nmea(b'GPRMC,080000,V,,,,')]
            a.sendall(b'bad\n' + b''.join(packets))
            for packet in packets:
                record = log.recv(256)
                stamp, = struct.unpack_from('<Q', record)
                self.assertGreaterEqual(stamp, before)
                self.assertEqual(record[8:], packet)
                before = stamp
            log.send(b'no commands')
            self.assertEqual(log.recv(8), b'')
            a.sendall(packets[0])
            expected = b''.join(packets) + packets[0]
            received = bytearray()
            while len(received) < len(expected):
                part = b.recv(256)
                self.assertTrue(part)
                received.extend(part)
            self.assertEqual(received, expected)
        self.socket_pair(True)
        with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as log:
            log.settimeout(1)
            log.connect(self.log_path)
            self.assertEqual(log.recv(8), b'')

    def test_split_and_reverse(self):
        a, b = self.socket_pair()
        data = nmea(b'GNGGA,,,,,,0,,,')
        a.sendall(b'bad\n' + data[:8])
        time.sleep(0.05)
        a.sendall(data[8:] + data)
        stream = bytearray()
        while len(stream) < len(data)*2:
            part = b.recv(128)
            self.assertTrue(part)
            stream.extend(part)
        self.assertEqual(bytes(stream), data*2)
        b.sendall(data)
        self.assertEqual(b.recv(1), b'')
        a.settimeout(.1)
        with self.assertRaises(socket.timeout):
            a.recv(1)


if __name__ == '__main__':
    unittest.main()
