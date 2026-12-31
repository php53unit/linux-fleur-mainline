#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Диагностика Miel PML1. На stdout попадают только проверенные метки."""
import argparse
import binascii
import os
from pathlib import Path
import select
import struct
import sys
import termios
import time
import tty

FRAME = struct.Struct("<4sHBBiI")
STEPS = ("", "ready", "enter", "last", "leave", "first", "done", "abort",
         "system_call", "system_reject", "system_return")


def decode(frame, tag):
    if len(frame) != FRAME.size:
        raise ValueError("оборван кадр PML1")
    magic, boot, step, cpu, rc, crc = FRAME.unpack(frame)
    if magic != b"PML1" or binascii.crc32(frame[:12]) != crc:
        raise ValueError("сигнатура или CRC32")
    if not 0 < boot == tag or cpu >= 8 or step not in range(1, len(STEPS)):
        raise ValueError("тег, CPU или этап")
    return STEPS[step], cpu, rc


def receive(fd, tag, seconds):
    # Буфер ограничен одним чтением и хвостом кадра. Консоль не сохраняем.
    buf = bytearray()
    until = time.monotonic() + seconds
    while True:
        remaining = until - time.monotonic()
        if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
            break
        chunk = os.read(fd, 4096)
        if not chunk:
            break
        buf.extend(chunk)
        while True:
            start = buf.find(b"PML1")
            if start < 0:
                del buf[:-3]
                break
            del buf[:start]
            if len(buf) < FRAME.size:
                break
            yield decode(buf[:FRAME.size], tag)
            del buf[:FRAME.size]
    if buf.startswith(b"PML1"):
        raise ValueError("оборван кадр PML1")


def capture(path, tag, seconds):
    fd = os.open(path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        saved = termios.tcgetattr(fd)
        try:
            tty.setraw(fd, termios.TCSANOW)
            attrs = termios.tcgetattr(fd)
            attrs[2] &= ~(termios.CRTSCTS | termios.CSTOPB | termios.PARENB | termios.CSIZE)
            attrs[2] |= termios.CLOCAL | termios.CREAD | termios.CS8
            attrs[4] = attrs[5] = termios.B921600
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
            if termios.tcgetattr(fd)[4:6] != [termios.B921600] * 2:
                raise ValueError("не удалось задать 921600")
            yield from receive(fd, tag, seconds)
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, saved)
    finally:
        os.close(fd)


def records(path, tag):
    with path.open("rb") as src:
        while frame := src.read(FRAME.size):
            yield decode(frame, tag)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--port", type=Path, help="приёмник UART на ПК, 921600 8N1")
    source.add_argument("--file", type=Path, help="файл кадров PML1")
    parser.add_argument("--tag", required=True, type=lambda word: int(word, 16))
    parser.add_argument("--seconds", type=int, default=90)
    args = parser.parse_args()
    if not 1 <= args.tag <= 0xffff or not 1 <= args.seconds <= 600:
        parser.error("требуются тег 0001..ffff и время 1..600 с")
    stream = (capture(args.port, args.tag, args.seconds) if args.port
              else records(args.file, args.tag))
    count = 0
    for step, cpu, rc in stream:
        count += 1
        print(f"PML1 {args.tag:04x} {step} cpu={cpu} rc={rc}", flush=True)
    if not count:
        raise ValueError("меток нет")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, termios.error) as exc:
        sys.exit("PML1_INVALID " + str(exc))
