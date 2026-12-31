#!/usr/bin/env python3
"""Проверить версию ядра и сохранность ramdisk и DT в boot v2."""
import argparse
import gzip
import hashlib
import re
import struct
from pathlib import Path


def unpack(data):
    if len(data) < 1652 or data[:8] != b"ANDROID!":
        raise ValueError("нет заголовка Android boot")
    kernel_size, _, ram_size, _, second_size, _, _, page, version, _ = struct.unpack_from(
        "<10I", data, 8)
    if version != 2 or second_size or page < 2048 or page & (page - 1):
        raise ValueError("ожидался boot v2 без second stage")
    align = lambda size: (size + page - 1) // page * page
    ram_offset = page + align(kernel_size)
    dt_offset = ram_offset + align(ram_size)
    dt_size = struct.unpack_from("<I", data, 1648)[0]
    if not kernel_size or not ram_size or not dt_size or dt_offset + dt_size > len(data):
        raise ValueError("неполный образ")
    kernel = gzip.decompress(data[page:page + kernel_size])
    match = re.search(rb"Linux version ([^ \x00]+)", kernel)
    if not match:
        raise ValueError("версия ядра не найдена")
    return (match.group(1).decode("ascii"), data[ram_offset:ram_offset + ram_size],
            data[dt_offset:dt_offset + dt_size])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--release", required=True)
    args = parser.parse_args()
    try:
        release, ram, dt = unpack(args.image.read_bytes())
        _, ref_ram, ref_dt = unpack(args.reference.read_bytes())
        if release != args.release:
            raise ValueError(f"версия {release!r}, ожидалась {args.release!r}")
        if ram != ref_ram or dt != ref_dt:
            raise ValueError("ramdisk или DT отличается от эталона")
    except (OSError, ValueError, EOFError, struct.error) as exc:
        parser.exit(1, f"Ошибка: {exc}\n")
    print(f"Версия {release}; ramdisk и DT совпадают с эталоном")
    print("SHA256", hashlib.sha256(args.image.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
