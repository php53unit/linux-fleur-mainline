#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Однонаправленная локальная передача NMEA. Нет буфера истории или журнала."""
import os
import re
import selectors
import socket
import struct
import sys
import time
from functools import reduce
from operator import xor


def frame(raw):
    line = raw.removesuffix(b'\r')
    if len(line) > 128 or not re.fullmatch(rb'\$G[NP](GGA|RMC),[ -~]+\*[0-9a-fA-F]{2}', line):
        return None
    if reduce(xor, line[1:-3], 0) != int(line[-2:], 16):
        return None
    if b'$' in line[1:] or b'*' in line[:-3]:
        return None
    return line + b'\r\n'


def degrees(raw, quadrant, positive, negative, limit):
    if quadrant not in (positive, negative):
        raise ValueError
    if not re.fullmatch(r'[0-9]{4,5}(?:\.[0-9]+)?', raw):
        raise ValueError
    whole, minutes = divmod(float(raw), 100)
    value = whole + minutes / 60
    if minutes >= 60 or not (0 <= value <= limit):
        raise ValueError
    return value if quadrant == positive else -value


def position(line):
    try:
        body, checksum = line.rstrip(b'\r\n').rsplit(b'*', 1)
        if len(checksum) != 2 or len(body) > 125 or not body.startswith((b'$GPGGA,', b'$GNGGA,')):
            return None
        if reduce(xor, body[1:], 0) != int(checksum, 16):
            return None
        row = body.decode('ascii').split(',')
        if row[6] not in ('1', '2', '3', '4', '5') or not 1 <= int(row[7]) <= 99:
            return ''
        lat = degrees(row[2], row[3], 'N', 'S', 90)
        lon = degrees(row[4], row[5], 'E', 'W', 180)
        return f'{lat:.6f} {lon:.6f} {int(row[7])}'
    except (ValueError, IndexError, OverflowError):
        return None


class Timing:
    """Один сеанс в RAM. Показания остаются доступны при обрыве USB."""
    def __init__(self, folder):
        self.folder = folder
        self.start = self.now()
        self.first = self.wall = self.used = self.peak = 0
        self.save()

    @staticmethod
    def now():
        return time.clock_gettime_ns(time.CLOCK_BOOTTIME) // 1_000_000

    def update(self, satellites):
        if satellites <= self.peak:
            return
        if not self.first:
            # Длительность не зависит от перевода часов, время фиксируем при получении.
            self.first = self.now()
            self.wall = int(time.time())
            self.used = satellites
        self.peak = satellites
        self.save()

    def fields(self):
        elapsed = (self.first or self.now()) - self.start
        return f' | {elapsed} {self.wall}'.encode()

    def save(self):
        try:
            name = os.path.join(self.folder, 'fix')
            with open(name + '.new', 'w', encoding='ascii') as f:
                print(self.start, self.first, self.used, self.peak, file=f)
            os.replace(name + '.new', name)
        except OSError:
            # Ошибка диагностики не должна остановить поток GeoClue.
            pass


class Snapshot:
    def __init__(self, folder=None):
        self.timing = Timing(folder) if folder else None
        self.size = 0
        self.fix = ''
        self.stamp = 0

    def update(self, packet):
        self.size += len(packet)
        if packet[3:6] == b'GGA':
            # Сброс сразу после потери фикса, даже если RMC ещё поступают.
            self.fix = position(packet) or ''
            self.stamp = time.monotonic()
            if self.fix and self.timing:
                self.timing.update(int(self.fix.split()[2]))

    def view(self):
        if time.monotonic() - self.stamp > 5:
            self.fix = ''
        data = f'on {self.size} {self.fix}'.strip().encode()
        return data + self.timing.fields() if self.timing else data


def relay(listeners, users):
    selector = selectors.DefaultSelector()
    clients = {}
    snapshot = Snapshot()
    buf = b''

    def drop(role):
        nonlocal buf, snapshot
        peer = clients.pop(role, None)
        if peer is not None:
            selector.unregister(peer)
            peer.close()
        if role == 'android':
            buf = b''
            snapshot = Snapshot()

    for role, server in listeners.items():
        server.setblocking(False)
        selector.register(server, selectors.EVENT_READ, (role, True))
    while True:
        if snapshot.fix:
            snapshot.view()
        for key, _ in selector.select(1 if snapshot.fix else None):
            role, server = key.data
            peer = key.fileobj
            if server:
                try:
                    client, _ = peer.accept()
                except BlockingIOError:
                    continue
                cred = client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
                uid = struct.unpack('iII', cred)[1]
                if uid != users[role] or (role == 'log' and role in clients):
                    client.close()
                    continue
                client.setblocking(False)
                if role == 'state':
                    with client:
                        try:
                            client.send(snapshot.view() if 'android' in clients else b'off 0')
                        except OSError:
                            pass
                    continue
                drop(role)
                if role == 'android':
                    snapshot = Snapshot(os.environ.get('RUNTIME_DIRECTORY'))
                clients[role] = client
                selector.register(client, selectors.EVENT_READ, (role, False))
                continue
            if clients.get(role) is not peer:
                continue
            try:
                data = peer.recv(4096)
            except BlockingIOError:
                continue
            except OSError:
                data = b''
            if not data or role != 'android':
                drop(role)
                continue
            buf += data
            while b'\n' in buf:
                raw, buf = buf.split(b'\n', 1)
                packet = frame(raw)
                out = clients.get('geoclue')
                if packet:
                    stamp = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
                    snapshot.update(packet)
                    # Отставший журнал отключаем, GeoClue и Android не ждут диск.
                    if 'log' in clients:
                        try:
                            record = struct.pack('<Q', stamp) + packet
                            if clients['log'].send(record) != len(record):
                                drop('log')
                        except OSError:
                            drop('log')
                if packet and out:
                    try:
                        # Нельзя копить старые координаты при медленном читателе.
                        if out.send(packet) != len(packet):
                            drop('geoclue')
                    except OSError:
                        drop('geoclue')
            if len(buf) > 129:
                drop('android')


if __name__ == '__main__':
    if int(os.environ['LISTEN_PID']) != os.getpid() or os.environ['LISTEN_FDS'] not in ('3', '4'):
        sys.exit(1)
    names = os.environ['LISTEN_FDNAMES'].split(':')
    if len(names) != int(os.environ['LISTEN_FDS']) or sorted(names) not in (
            ['android', 'geoclue', 'state'], ['android', 'geoclue', 'log', 'state']):
        sys.exit(1)
    relay({name: socket.socket(fileno=fd) for fd, name in enumerate(names, 3)},
          dict(android=int(sys.argv[1]), geoclue=int(sys.argv[2]), state=0, log=1000))
