#!/usr/bin/env python3
"""Экспериментальный сервис встроенных пакетов CCCI FS.

Требует отдельного каталога данных. Для MT6781 реализована часть операций FS.
"""
import argparse
import os
import struct
import sys

import ccci_fs_packet as packet
from ccci_fs_backend import Backend, CMPT_ARGS, CMPT_READ, CMPT_STATUS, integer

HEADER = struct.Struct("<4I")
RX, TX = 14, 15
# Предел записи port_dev_write в текущем драйвере.
MAX_FRAME = 3584 - 128 + 20


MORE = 1 << 31
TRACE = 1 << 30
PREFIX = HEADER.size + packet.WORD.size
CHUNK = MAX_FRAME - PREFIX


def frames(data0, index, payload, channel):
    # Код операции повторяется после заголовка каждого фрагмента.
    if not 8 <= len(payload) <= packet.MAX_SIZE:
        raise ValueError("неверный размер пакета CCCI FS")
    for start in range(4, len(payload), CHUNK):
        chunk = payload[start:start + CHUNK]
        flags = MORE if start + len(chunk) < len(payload) else 0
        yield HEADER.pack(data0 | flags, PREFIX + len(chunk), channel, index) + payload[:4] + chunk


def path_shape(raw, drives):
    # Только категория для журнала. Никаких имён, фрагментов пути или сырых байт.
    try:
        text = raw.decode("utf-16-le").removesuffix("\0")
    except UnicodeDecodeError:
        return "encoding"
    if "\0" in text:
        return "nul"
    if len(text) < 3 or text[1] != ":":
        return "prefix"
    if text[0].upper() not in drives:
        return "unmapped-drive"
    if text[2] not in "/\\":
        return "relative"
    if len(text) == 3:
        return "root"
    parts = text[3:].replace("\\", "/").split("/")
    if any(part in (".", "..") for part in parts):
        return "dot"
    if "" in parts[:-1]:
        return "empty-component"
    return "trailing-separator" if not parts[-1] else "regular"


def path_detail(raw, drives):
    shape = path_shape(raw, drives)
    detail = f" path_shape={shape}"
    if shape == "encoding":
        return detail
    text = raw.decode("utf-16-le")
    # Индекс в таблице ccci_mdinit 0x2d910, без имени и произвольных букв.
    if len(text) >= 2 and text[1] == ":" and text[0] in "ZXYWVUTSRQ":
        detail += f" disk_index={'ZXYWVUTSRQ'.index(text[0])}"
    if shape == "nul":
        detail += f" padding={int(chr(0) not in text.rstrip(chr(0)))}"
    if shape == "empty-component":
        detail += f" after_root={int(text[3] in ('/', chr(92)))}"
    return detail


class Transport:
    def __init__(self, dispatch, trace=False, drives=()):
        self.drives = drives
        self.dispatch = dispatch
        self.pending = {}
        self.trace = trace
        self.requests = 0

    def feed(self, frame):
        if not PREFIX < len(frame) <= MAX_FRAME:
            raise ValueError("неверный размер кадра CCCI FS")
        data0, size, channel, index = HEADER.unpack_from(frame)
        if size != len(frame) or channel & 0xffff != RX or index >= 5:
            raise ValueError("неверный заголовок CCCI FS")
        tag = data0 & ~(MORE | TRACE)
        op = frame[HEADER.size:PREFIX]
        # Разные индексы могут чередоваться. До последней части не пишем в FS.
        previous, payload = self.pending.pop(index, (tag, bytearray(op)))
        if tag != previous or payload[:4] != op:
            raise ValueError("несогласованные части CCCI FS")
        payload.extend(frame[PREFIX:])
        if len(payload) > packet.MAX_SIZE:
            raise ValueError("переполнение буфера CCCI FS")
        if data0 & MORE:
            self.pending[index] = tag, payload
            return ()
        try:
            response = self.dispatch(bytes(payload))
        except ValueError:
            if self.trace:
                print(f"fs invalid op={packet.WORD.unpack(op)[0]:04x} bytes={len(payload)}",
                      flush=True)
            raise
        self.requests += 1
        if self.trace:
            _, values = packet.decode(response)
            is_cmpt = packet.WORD.unpack(op)[0] == CMPT_READ
            if is_cmpt:
                done, status = CMPT_STATUS.unpack(values[0])
            else:
                status = integer(values[0]) if values else 0
            # Только метаданные. Не записываем имена, дескрипторы или данные.
            if (self.requests <= 32 or self.requests % 256 == 0
                    or (status < 0 and self.requests <= 1024)):
                operation, args = packet.decode(payload)
                lengths = ",".join(str(len(arg)) for arg in args)
                detail = ""
                if is_cmpt:
                    detail = f" done={done:#x} bytes={len(values[3])}"
                    if len(args) == 2 and len(args[1]) == CMPT_ARGS.size:
                        steps, flags, _, _, _, _ = CMPT_ARGS.unpack(args[1])
                        detail += f" steps={steps & 0x1f:#x} mode={flags & 0x30100:#x}"
                elif operation == 0x1010 and status >= 0:
                    detail = f" attr={status:#x}"
                elif operation in (0x1001, 0x1011) and len(args) >= 2 and len(args[1]) == 4:
                    # Из флагов OPEN нужны только режим доступа и создание.
                    flags = integer(args[1])
                    detail = f" mode={flags & 0x30100:#x}"
                if operation in (0x1012, 0x1013):
                    detail = f" record={len(values[1])} name_bytes={len(values[2])}"
                if (self.drives and args and (status < 0 or len(args[0]) == 26) and
                        operation in (CMPT_READ, 0x1001, 0x100f, 0x1010, 0x1011, 0x1012)):
                    detail += path_detail(args[0], self.drives)
                print(f"fs n={self.requests} op={operation:04x} sizes={lengths} "
                      f"error={min(0, status)}{detail}", flush=True)
        return tuple(frames(tag, index, response, TX))


def serve_fd(fd, backend, trace=False):
    transport = Transport(backend.dispatch, trace, backend.roots)
    if trace:
        print("fs ready", flush=True)
    while True:
        frame = os.read(fd, 65536)
        if not frame:
            if transport.pending:
                raise RuntimeError("не завершена передача CCCI FS")
            return
        if trace and transport.requests == 0 and len(frame) >= HEADER.size:
            flags, size, channel, index = HEADER.unpack_from(frame)
            print(f"fs rx={len(frame)} size={size} channel={channel & 0xffff} "
                  f"index={index} flags={flags >> 30}", flush=True)
        for response in transport.feed(frame):
            if os.write(fd, response) != len(response):
                raise RuntimeError("неполная запись ответа CCCI FS")
            if trace and transport.requests == 1:
                print(f"fs tx={len(response)}", flush=True)


def serve(device, backend, trace):
    fd = os.open(device, os.O_RDWR | os.O_CLOEXEC)
    try:
        serve_fd(fd, backend, trace)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="выделенный каталог данных модема")
    layout = parser.add_mutually_exclusive_group(required=True)
    layout.add_argument("--drive", help="буква одного диска CCCI")
    layout.add_argument("--fleur", action="store_true", help="подкаталоги Z, X, Y и V в --root")
    parser.add_argument("--trace", action="store_true", help="только коды, длины и ошибки FS")
    parser.add_argument("--device", default="/dev/ccci_fs")
    parser.add_argument("--writable", action="store_true", help="разрешить запись в каталог")
    args = parser.parse_args()
    try:
        backend = Backend(args.root, args.drive, args.writable)
        try:
            serve(args.device, backend, args.trace)
        finally:
            backend.close()
    except (OSError, ValueError, RuntimeError) as exc:
        print("CCCI FS:", type(exc).__name__, getattr(exc, "errno", None), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
