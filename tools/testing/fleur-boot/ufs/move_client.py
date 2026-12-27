#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Ограниченный клиент Miel A. Только команда install начинает запись."""
import argparse
import ctypes
import errno
from hashlib import sha256
import os
from pathlib import Path
import struct
import time

from usb_client import line, send, require

BLOCK = 4 << 20
EMPTY = sha256(bytes(BLOCK)).digest()


def manifest(path):
    require(path.is_file() and not path.is_symlink(), "нужен обычный файл")
    size = path.stat().st_size
    require(16*BLOCK <= size <= 128 << 30 and size % 4096 == 0, "размер образа")
    result = bytearray()
    with path.open("rb", buffering=0) as source:
        for pos in range(0, size, BLOCK):
            length = min(BLOCK, size - pos)
            try:
                data = os.lseek(source.fileno(), pos, os.SEEK_DATA)
            except OSError as e:
                if e.errno != errno.ENXIO:
                    raise
                data = size
            if data >= pos + length and length == BLOCK:
                result.extend(EMPTY)
                continue
            buf = os.pread(source.fileno(), length, pos)
            require(len(buf) == length, "короткое чтение")
            result.extend(sha256(buf).digest())
    require(result[:32] != EMPTY, "пустой первый блок")
    return bytes(result)


def compress(data):
    lib = ctypes.CDLL("libzstd.so.1")
    lib.ZSTD_compress.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p,
                                  ctypes.c_size_t, ctypes.c_int)
    lib.ZSTD_compress.restype = ctypes.c_size_t
    buf = ctypes.create_string_buffer(BLOCK + 65536)
    n = lib.ZSTD_compress(buf, len(buf), data, len(data), 3)
    require(0 < n <= len(buf), "ошибка сжатия")
    return buf.raw[:n]


def transfer(port, command, source=None, hashes=None, progress=print):
    if command in ("install", "probe"):
        require(source is not None and hashes, "нужен проверенный образ")
        tag = sha256(hashes).hexdigest()[:32]
        send(port, "PROBE" if command == "probe" else "LOAD " + tag)
    else:
        require(command in ("test", "verify"), "команда")
        send(port, command.upper())
    last = -1
    pos = previous = -1
    packed = b""
    probed = False
    wire = sent = checks = passes = counters = 0
    locked = False
    start = stamp = time.monotonic()
    while True:
        reply = line(port)
        require(reply.startswith("MIEL "), "нарушение протокола")
        if reply.startswith("MIEL GET "):
            require(command in ("install", "probe") and not locked, "неожиданный запрос блока")
            i, offset, width = map(int, reply.split()[2:])
            require(0 <= i < len(hashes)//32 and width in (480, 512, 1024, 2048, 4096, 8192, 16384),
                    "параметры кадра")
            if i != last:
                require(i > last and offset == 0 and (last >= 0 or i == 0) and
                        (last < 0 or pos == len(packed)), "порядок блоков")
                source.seek(i * BLOCK)
                data = source.read(BLOCK)
                require(data and sha256(data).digest() == hashes[32*i:32*(i+1)], "данные изменены")
                packed = compress(data)
                pos = previous = 0
                sent += 1
                last = i
            require(offset in (previous, pos) and offset < len(packed), "порядок порций")
            header = struct.pack(">II", i, offset)
            if not offset:
                header += struct.pack(">I", len(packed))
            take = min(len(packed) - offset, width - len(header) - 32)
            body = (header + packed[offset:offset + take]).ljust(width-32, b"\0")
            frame = body + sha256(body).digest()
            require(port.write(frame) == width, "короткая запись USB")
            previous, pos = offset, offset + take
            wire += width
        elif reply.startswith(("MIEL WRITE ", "MIEL CHECK ")):
            if time.monotonic() - stamp > 40:
                progress(reply)
                stamp = time.monotonic()
        else:
            progress(reply)
            if reply.startswith("MIEL PASS "):
                passes += 1
            elif reply.startswith("MIEL VERIFIED "):
                checks += 1
                if command == "install":
                    require(int(reply.split()[2]) == len(hashes)//32 and
                            int(reply.split()[3]) == os.fstat(source.fileno()).st_size,
                            "неполная проверка")
            elif reply.startswith("MIEL PROBED "):
                probed = int(reply.split()[2]) == sent and sent > 0
            elif reply == "MIEL LOCKED":
                locked = True
            elif reply == "MIEL COUNTERS STABLE":
                counters += 1
            elif reply == "MIEL DONE":
                require(counters == 1 and (passes == 2 if command == "test" else
                        probed if command == "probe" else checks == 1),
                        "нет результата")
                if command in ("install", "probe"):
                    require((locked or command == "probe") and sent, "нет подтверждения защиты")
                    progress(f"Отправлено {wire} байт. Всего блоков {sent}")
                return
            elif not reply.startswith(("MIEL READ ", "MIEL REPLACE",
                                       "MIEL FLUSHED", "MIEL STATS ")):
                raise ValueError("отказ сервиса " + reply[:110])
        now = time.monotonic()
        if now - stamp > 60:
            progress(f"Принято устройством до блока {last}, отправлено {wire >> 20} МиБ за {now-start:.0f} с")
            stamp = now


class SerialChannel:
    # Читаем ответ на запрос целиком, не создавая системный вызов на каждый байт.
    def __init__(self, port):
        self.port = port
        self.write = port.write
        self.pending = bytearray()

    def readline(self, limit):
        while b"\n" not in self.pending and len(self.pending) < limit:
            chunk = self.port.read(min(limit, self.port.in_waiting or 1))
            require(chunk, "тайм-аут ответа")
            self.pending.extend(chunk)
        n = self.pending.find(b"\n") + 1
        require(0 < n < limit, "неверный ответ")
        result = bytes(self.pending[:n])
        del self.pending[:n]
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["hash", "test", "probe", "install", "verify"])
    p.add_argument("--image", type=Path)
    p.add_argument("--hashes", type=Path)
    p.add_argument("--replace-userdata", action="store_true")
    args = p.parse_args()
    os.umask(0o077)
    if args.action in ("hash", "install", "probe"):
        require(args.image and args.hashes, "укажите --image и --hashes")
        hashes = args.hashes.read_bytes() if args.action == "probe" else manifest(args.image)
        if args.action == "hash":
            with args.hashes.open("xb") as f:
                f.write(hashes)
            print("Блоков", len(hashes)//32, "SHA-256 таблицы", sha256(hashes).hexdigest())
            return
        if args.action == "install":
            require(args.replace_userdata and hashes == args.hashes.read_bytes(), "запись запрещена")

    import serial
    import serial.tools.list_ports
    devices = [d.device for d in serial.tools.list_ports.comports()
               if (d.vid, d.pid, d.product) == (0x1d6b, 0x0104, "Miel USB inventory A")]
    require(len(devices) == 1, "нет единственного Miel USB A")
    with serial.Serial(devices[0], timeout=480, write_timeout=90, exclusive=True) as port:
        port.reset_input_buffer()
        port = SerialChannel(port)
        send(port, "STATUS")
        require(line(port) == "MIEL SERVICE A ufs", "нужен режим UFS")
        if args.action in ("install", "probe"):
            with args.image.open("rb") as source:
                transfer(port, args.action, source, hashes)
        else:
            transfer(port, args.action)


if __name__ == "__main__":
    main()
