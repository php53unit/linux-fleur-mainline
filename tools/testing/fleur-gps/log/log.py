#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Log GPS на Miel. Один процесс, один активный архив, восстановление выбора пользователя."""
import binascii
import csv
import ctypes as ct
import errno
import os
from pathlib import Path
import select
import shutil
import signal
import socket
import stat
import struct
import sys
import tempfile
import time

PERIOD = 20_000_000
BLOCK = 10_000_000_000
RESERVE = 1 << 30
GPS = '/run/fleur-gps.sock'
FEED = '/run/fleur-gnss/log.sock'
IIO = Path('/sys/bus/iio/devices')
HEADER = struct.Struct('<4sQQII')
SAMPLE = struct.Struct('<6i')
ROW = struct.Struct('<ci')
Z = ct.CDLL('libzstd.so.1')
Z.ZSTD_compressBound.argtypes = [ct.c_size_t]
Z.ZSTD_compressBound.restype = ct.c_size_t
Z.ZSTD_compress.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_char_p, ct.c_size_t, ct.c_int]
Z.ZSTD_compress.restype = ct.c_size_t
Z.ZSTD_isError.argtypes = [ct.c_size_t]


def compress(data):
    out = ct.create_string_buffer(Z.ZSTD_compressBound(len(data)))
    size = Z.ZSTD_compress(out, len(out), data, len(data), 3)
    if Z.ZSTD_isError(size):
        raise OSError('zstd')
    return out.raw[:size]


def now():
    return time.clock_gettime_ns(time.CLOCK_BOOTTIME)


def nav(line):
    # Храним исходные десятичные разряды NMEA, не округляем до точности GUI.
    fields = line.split(b',')
    if fields[0] not in (b'$GPGGA', b'$GNGGA', b'$GPRMC', b'$GNRMC') or len(fields) < 10:
        raise ValueError
    gga = fields[0].endswith(b'GGA')
    start = 2 if gga else 3
    point = fields[start:start+4]
    valid = (fields[6] in (b'1', b'2', b'3', b'4', b'5') and
             fields[7].isdigit() and 0 < int(fields[7]) <= 99) if gga else fields[2] == b'A'
    valid = valid and point[1] in (b'N', b'S') and point[3] in (b'E', b'W')
    for raw, limit in zip(point[::2], (90, 180)):
        if not valid:
            break
        deg, minutes = divmod(float(raw), 100)
        valid = 0 <= deg and 0 <= minutes < 60 and deg + minutes/60 <= limit
    return fields, start, point if valid else None


class Block:
    def __init__(self, stamp):
        self.start = stamp
        self.wall = time.time_ns()
        self.last = self.point = None
        self.data = bytearray()

    def put(self, tag, stamp, value=b''):
        self.data.extend(ROW.pack(tag, (stamp - self.start) // 1000))
        self.data.extend(value)

    def axes(self, stamp, pair):
        if None in pair:
            self.last = None
            tag = b'A' if pair[0] else b'W' if pair[1] else b'-'
            group = pair[0] or pair[1]
            self.put(tag, stamp, struct.pack('<3i', *group) if group else b'')
        elif pair == self.last:
            self.put(b'=', stamp)
        else:
            self.last = pair
            self.put(b'I', stamp, SAMPLE.pack(*pair[0], *pair[1]))

    def gps(self, stamp, packet):
        try:
            line, _ = packet.rsplit(b'*', 1)
            fields, start, point = nav(line)
        except (ValueError, IndexError, OverflowError):
            self.gap(stamp)
            return False
        if point is not None and point == self.point:
            fields[start:start+4] = [b'=']
        self.point = point
        body = b','.join(fields)
        self.put(b'G', stamp, bytes([len(body)]) + body)
        return point is not None

    def gap(self, stamp):
        self.point = None
        self.put(b'!', stamp)

    def encode(self):
        plain = HEADER.pack(b'FLG1', self.start, self.wall, len(self.data),
                            binascii.crc32(self.data)) + self.data
        return compress(plain)


def rows(stream):
    # Каждый кадр независим. При обрыве предыдущие проверенные блоки пригодны.
    while header := stream.read(HEADER.size):
        magic, base, wall, size, crc = HEADER.unpack(header)
        if magic != b'FLG1' or size > 1 << 20:
            raise ValueError
        body = stream.read(size)
        if len(body) != size or binascii.crc32(body) != crc:
            raise ValueError
        at = 0
        point = axes = None
        while at < size:
            tag, offset = ROW.unpack_from(body, at)
            at += ROW.size
            result = [wall + offset*1000, base + offset*1000, tag.decode()]
            if tag == b'G':
                length = body[at]
                at += 1
                fields = body[at:at+length].split(b',')
                at += length
                idx = 2 if fields[0].endswith(b'GGA') else 3
                if fields[idx] == b'=':
                    if not point:
                        raise ValueError
                    fields[idx:idx+1] = point
                line = b','.join(fields)
                _, _, point = nav(line)
                result += ['']*6 + [int(bool(point)), line.decode('ascii')]
            elif tag == b'!':
                point = None
                result += ['']*8
            else:
                if tag == b'I':
                    axes = SAMPLE.unpack_from(body, at)
                    at += SAMPLE.size
                elif tag == b'=' and axes is not None:
                    pass
                elif tag in (b'A', b'W', b'-'):
                    xyz = struct.unpack_from('<3i', body, at) if tag != b'-' else ('',)*3
                    at += 12 if tag != b'-' else 0
                    axes = xyz + ('',)*3 if tag == b'A' else ('',)*3 + xyz
                else:
                    raise ValueError
                result += list(axes) + ['', '']
            yield result


def export():
    writer = csv.writer(sys.stdout)
    writer.writerow(('utc_ns', 'boottime_ns', 'type', 'ax', 'ay', 'az', 'gx', 'gy', 'gz',
                     'fix_reported', 'nmea_without_checksum'))
    try:
        writer.writerows(rows(sys.stdin.buffer))
    except (IndexError, UnicodeError, struct.error, ValueError):
        sys.exit('Повреждён или оборван блок Log GPS')


class Motion:
    def __init__(self):
        self.groups = [[], []]
        self.retry = 0

    def close(self):
        for group in self.groups:
            for fd in group:
                os.close(fd)
            group.clear()

    def read(self, stamp):
        if not all(self.groups) and stamp >= self.retry:
            self.retry = stamp + 1_000_000_000
            self.close()
            for d in IIO.glob('iio:device*'):
                try:
                    if (d/'name').read_text().strip() != 'fleur-nanohub':
                        continue
                except OSError:
                    continue
                for group, kind in zip(self.groups, ('accel', 'anglvel')):
                    try:
                        for axis in 'xyz':
                            group.append(os.open(d/f'in_{kind}_{axis}_raw', os.O_RDONLY))
                    except OSError:
                        for fd in group:
                            os.close(fd)
                        group.clear()
                break
        result = []
        for group in self.groups:
            try:
                result.append(tuple(int(os.pread(fd, 32, 0)) for fd in group) or None)
            except (OSError, ValueError):
                result.append(None)
                for fd in group:
                    os.close(fd)
                group.clear()
        return tuple(result)


def request(path, op, timeout):
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as s:
        s.settimeout(timeout)
        s.connect(path)
        s.sendall(op)
        return s.recv(32)


def space(folder):
    if shutil.disk_usage(folder).free < RESERVE:
        raise OSError(errno.ENOSPC, 'reserve')


class Recording:
    def __init__(self, folder):
        space(folder)
        self.folder = folder
        self.imu = Motion()
        self.file = self.feed = self.hour = None
        self.retry = self.fix = self.last_packet = 0
        self.bad_imu = self.in_gap = False
        self.begin = self.next = now()
        self.block = Block(self.begin)

    def status(self):
        if self.bad_imu:
            return b'imu'
        return b'on' if self.fix and now() - self.fix < 2_500_000_000 else b'wait'

    def flush(self):
        if not self.block.data:
            return
        data = self.block.encode()
        hour = time.strftime('%Y%m%dT%H', time.gmtime(self.block.wall / 1e9))
        if hour != self.hour:
            if self.file:
                self.file.close()
            fd, _ = tempfile.mkstemp(prefix=hour+'Z-', suffix='.flg.zst', dir=self.folder)
            self.file = os.fdopen(fd, 'wb')
            self.hour = hour
        self.file.write(data)
        self.file.flush()
        os.fdatasync(self.file.fileno())

    def close(self, *, write=True):
        self.imu.close()
        if self.feed:
            self.feed.close()
        try:
            if write:
                self.flush()
        finally:
            if self.file:
                self.file.close()

    def tick(self):
        t = now()
        if t - self.block.start >= BLOCK:
            self.flush()
            self.block = Block(now())
            space(self.folder)
            t = now()
        if t >= self.next:
            pair = self.imu.read(t)
            self.block.axes(t, pair)
            self.bad_imu = None in pair
            # После задержки не создаём вымышленных отсчётов за пропущенное время.
            self.next += ((t - self.next) // PERIOD + 1) * PERIOD
        if t - (self.last_packet or self.begin) > 2_500_000_000 and not self.in_gap:
            self.block.gap(t)
            self.in_gap = True
        if not self.feed and t >= self.retry:
            self.retry = t + 1_000_000_000
            s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            s.setblocking(False)
            try:
                s.connect(FEED)
                self.feed = s
            except OSError:
                s.close()
        if self.feed:
            for _ in range(16):
                try:
                    data = self.feed.recv(160)
                except BlockingIOError:
                    break
                except OSError:
                    data = b''
                if not 8 < len(data) <= 140:
                    self.feed.close()
                    self.feed = None
                    self.fix = 0
                    self.in_gap = True
                    self.block.gap(now())
                    break
                stamp, = struct.unpack_from('<Q', data)
                if stamp < max(self.begin, self.block.start - BLOCK) or stamp > now():
                    continue
                self.in_gap = False
                self.last_packet = stamp
                self.fix = stamp if self.block.gps(stamp, data[8:]) else 0
        return max(0, self.next - now()) / 1e9


def enabled(folder):
    path = folder / 'enabled'
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            return False
        with path.open('rb') as stream:
            return stream.read(3) == b'1\n'
    except FileNotFoundError:
        return False


def remember(folder, value):
    path = folder / 'enabled'
    if value:
        # Только полностью записанный флаг разрешает восстановление.
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as temp:
            try:
                temp.write(b'1\n')
                temp.flush()
                os.fsync(temp.fileno())
                os.replace(temp.name, path)
            finally:
                Path(temp.name).unlink(missing_ok=True)
    else:
        # Отменить автозапуск можно даже при нехватке места для архива.
        path.unlink(missing_ok=True)
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def serve(server, folder):
    stopped = False
    def stop(*_):
        nonlocal stopped
        stopped = True

    def failed(exc):
        nonlocal rec, state
        state = b'full' if exc.errno == errno.ENOSPC else b'error'
        if rec:
            try:
                rec.close(write=False)
            except OSError:
                pass
            rec = None

    signal.signal(signal.SIGTERM, stop)
    rec = None
    state = b'off'
    # В Phosh за готовностью приёмника уже следит fleur-log-gps.
    # При перезапуске журнала повторно включать сам GPS не требуется.
    restore = True
    while not stopped:
        try:
            if restore:
                restore = False
                if enabled(folder):
                    rec = Recording(folder)
            wait = rec.tick() if rec else 1
            if not select.select([server], [], [], wait)[0]:
                continue
            with server.accept()[0] as peer:
                if struct.unpack('iII', peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1] != os.getuid():
                    continue
                peer.settimeout(.05)
                try:
                    cmd = peer.recv(16)
                except OSError:
                    continue
                try:
                    if cmd == b'on' and not rec:
                        space(folder)
                        try:
                            if request(GPS, b'status', .5) == b'off':
                                request(GPS, b'on', 4)
                        except OSError:
                            pass
                        rec = Recording(folder)
                        remember(folder, True)
                    elif cmd == b'off':
                        remember(folder, False)
                        old, rec = rec, None
                        if old:
                            old.close()
                        state = b'off'
                except OSError as exc:
                    # Ответ о нехватке места должен дойти до закрытия сокета.
                    failed(exc)
                status = rec.status() if rec else state
                try:
                    peer.sendall(status if cmd in (b'on', b'off', b'status') else b'error')
                except OSError:
                    pass
        except OSError as exc:
            failed(exc)
    if rec:
        rec.close()


if __name__ == '__main__':
    if sys.argv[1:] == ['--csv']:
        export()
    elif os.environ.get('LISTEN_PID') == str(os.getpid()) and os.environ.get('LISTEN_FDS') == '1':
        serve(socket.socket(fileno=3), Path(os.environ['STATE_DIRECTORY']))
    else:
        sys.exit(1)
