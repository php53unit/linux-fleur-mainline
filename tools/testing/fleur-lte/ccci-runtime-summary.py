#!/usr/bin/env python3
"""Извлечь только метаданные AP runtime из снимка /proc/ccci_dump."""
import re
import struct
import sys

ROW = re.compile(rb"^([0-9A-F]{3,}): ([0-9A-F]{8}) ([0-9A-F]{8}) ([0-9A-F]{8}) ([0-9A-F]{8})$")


def summarize(log):
    marker = log.find(b"AP runtime data")
    if marker < 0:
        raise ValueError("Нет AP runtime data")
    lines = log[marker:].splitlines()
    base = next((i for i, line in enumerate(lines[:8]) if line.startswith(b"Base:")), None)
    if base is None:
        raise ValueError("Нет начала дампа")
    data = bytearray()
    for line in lines[base + 1:]:
        row = ROW.fullmatch(line)
        if not row:
            break
        if int(row[1], 16) != len(data) or len(data) >= 2048:
            raise ValueError("Нарушена последовательность дампа")
        for word in row.groups()[1:]:
            data.extend(struct.pack("<I", int(word, 16)))
    result = []
    offset = 0
    for expected in range(64):
        if offset + 8 > len(data):
            raise ValueError("Неполный дамп заголовков")
        feature, support, _, size = struct.unpack_from("<BB2sI", data, offset)
        if feature != expected or offset + 8 + size > min(len(data), 2048):
            raise ValueError("Некорректная запись runtime")
        result.append((feature, support & 15, support >> 4, size))
        offset += 8 + size
    return result


if __name__ == "__main__":
    try:
        for feature, mask, version, size in summarize(sys.stdin.buffer.read()):
            print(f"id={feature} mask={mask} ver={version} len={size}")
    except ValueError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)
