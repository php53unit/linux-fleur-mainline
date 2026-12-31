#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Общие эфемериды MediaTek для mnld. В запросах нет данных приёмника."""
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import time
from functools import reduce
from operator import xor

HOSTS = ('sgepodownload.mediatek.com', 'sfepodownload.mediatek.com')
FILES = {'EPO_GR_3_1': 'EPO.DAT', 'QG_R': 'QEPO.DAT',
         'QGA': 'QEPO_GA.DAT', 'QBD2': 'QEPO_BD.DAT'}
PORT = Path('/sys/module/conn405/parameters/gps422_l1')
GPS = Path('/run/fleur-epo-data')
EPOCH = 315964800
GPS_GLONASS = bytes(range(1, 33)) + bytes(range(65, 89))


def active():
    return os.pread(port_fd, 64, 0).startswith(b'opened=1 ')


def valid(name, data, hour):
    if name not in FILES or not data or len(data) % 72 or len(data) > 48384:
        return False
    blocks = [data[i:i+72] for i in range(0, len(data), 72)]
    if any(reduce(xor, b) for b in blocks):
        return False
    if name in ('QGA', 'QBD2'):
        marker, first, last = (254, 101, 136) if name == 'QGA' else (255, 201, 254)
        if blocks.pop(0)[3] != marker or not blocks:
            return False
        ids = [b[3] for b in blocks]
        if not (first <= min(ids) and max(ids) <= last and ids == sorted(set(ids))):
            return False
    else:
        count = 12 if name == 'EPO_GR_3_1' else 1
        if data[3::72] != GPS_GLONASS * count:
            return False
    start = int.from_bytes(blocks[0][:3], 'little')
    lifetime = 72 if name == 'EPO_GR_3_1' else 6
    return (start <= hour < start + lifetime and
            all(int.from_bytes(b[:3], 'little') == start + 6 * (i // 56)
                for i, b in enumerate(blocks)))


def mobile():
    # У CCCI имя устройства NM и имя реального интерфейса различаются.
    info = subprocess.check_output(['/usr/bin/nmcli', '-g', 'GENERAL.IP-IFACE,IP4.DNS',
                                    'device', 'show'], timeout=4, text=True)
    for block in info.strip().split('\n\n'):
        fields = block.splitlines()
        if len(fields) >= 2 and re.fullmatch('ccmni[0-9]+', fields[0]):
            return fields[0], str(ipaddress.IPv4Address(fields[1]))
    raise OSError('no mobile route')


def answer(request, reply):
    # При подключённом Wi-Fi DNS оператора может маршрутизироваться через
    # роутер. Запрашиваем только A у DNS текущего ccmni, TLS проверяет имя.
    if (len(reply) < len(request) or reply[:2] != request[:2] or
            reply[12:len(request)] != request[12:]):
        raise ValueError('DNS question')
    flags, q, count = struct.unpack_from('!HHH', reply, 2)
    if flags & 0xfa0f != 0x8000 or q != 1:
        raise ValueError('DNS status')
    p = len(request)
    for _ in range(count):
        while p < len(reply) and 0 < reply[p] < 64:
            p += 1 + reply[p]
        if p >= len(reply) or 0 < reply[p] < 192:
            raise ValueError('DNS name')
        p += 2 if reply[p] else 1
        kind, group, _, size = struct.unpack_from('!HHIH', reply, p)
        p += 10
        if kind == group == 1 and size == 4:
            ip = ipaddress.IPv4Address(reply[p:p+4])
            if ip.is_global and not ip.is_multicast:
                return str(ip)
        p += size
    raise ValueError('no A')


def cellular_route(host, route):
    dev, dns = route
    labels = b''.join(bytes([len(x)]) + x.encode('ascii') for x in host.split('.'))
    request = os.urandom(2) + struct.pack('!5H', 256, 1, 0, 0, 0) + labels + b'\0\0\1\0\1'
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, dev.encode())
        s.connect((dns, 53))
        s.send(request)
        ip = answer(request, s.recv(2048))
    return ['--interface', 'if!' + dev, '--resolve', f'{host}:443:{ip}']


def fetch(host, route, filename, limit):
    if not active():
        raise InterruptedError
    cmd = ['/usr/bin/curl', '-q', '-fs', '--proto', '=https', '--noproxy', '*',
           '--max-filesize', str(limit), '--connect-timeout', '4', '--max-time', '9',
           '--user-agent', 'EPO', '--write-out', '%{http_code}', *route,
           f'https://{host}/{filename}']
    result = subprocess.check_output(cmd, timeout=11)
    if result[-3:] != b'200' or len(result) > limit + 3:
        raise ValueError('HTTP')
    return result[:-3]


def download(name, host, route, hour):
    check = fetch(host, route, name + '.MD5', 64).rstrip(b'\x00 \t\r\n').lower()
    data = fetch(host, route, name + '.DAT', 48384)
    # Контрольная сумма Xiaomi дополняет проверку HTTPS.
    if (hashlib.md5(data, usedforsecurity=False).hexdigest().encode() != check
            or not valid(name, data, hour)):
        raise ValueError('EPO')
    return data


def fresh(path, name, now, hour):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return False
    with os.fdopen(fd, 'rb') as f:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_uid != os.getuid():
            raise OSError('unexpected file')
        age = now - st.st_mtime
        return 0 <= age < (86400 if name == 'EPO_GR_3_1' else 3600) and valid(name, f.read(48385), hour)


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            if not active():
                raise InterruptedError
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def update(fallback):
    if not active():
        return
    if GPS.is_symlink() or GPS.stat().st_uid != os.getuid():
        raise OSError('unexpected directory')
    now = time.time()
    hour = int((now - EPOCH) // 3600)
    missing = [name for name, file in FILES.items() if not fresh(GPS / file, name, now, hour)]
    for cellular in (False, True):
        for host in HOSTS:
            if not missing or not active():
                return
            try:
                if cellular and not fallback:
                    break
                route = cellular_route(host, fallback) if cellular else []
                for name in missing.copy():
                    try:
                        data = download(name, host, route, hour)
                    except ValueError:
                        # Ошибка одного прогноза не отменяет другие созвездия.
                        continue
                    except subprocess.CalledProcessError as error:
                        if error.returncode == 22:  # curl, HTTP 4xx/5xx
                            continue
                        raise
                    replace(GPS / FILES[name], data)
                    missing.remove(name)
                    print('OK', name, len(data), 'ccmni' if cellular else 'default', flush=True)
            except InterruptedError:
                if not active():
                    return
            except (OSError, ValueError, struct.error, subprocess.SubprocessError):
                continue
    if missing:
        raise SystemExit('EPO unavailable: ' + ','.join(missing))


if __name__ == '__main__':
    # Статус L1 доступен только root. Не расширяем права mnld и не
    # передаём дескриптор дочернему curl. Сеть и запись идут от UID gps.
    port_fd = os.open(PORT, os.O_RDONLY | os.O_CLOEXEC)
    if not active():
        sys.exit(0)
    try:
        fallback = mobile()
    except (OSError, ValueError, subprocess.SubprocessError):
        fallback = None
    os.setgroups([])
    os.setgid(1021)
    os.setuid(1021)
    update(fallback)
