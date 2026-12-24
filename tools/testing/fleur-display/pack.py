#!/usr/bin/env python3
"""Собрать экспериментальный boot v2 из проверенного образа Fleur."""
import argparse
import gzip
import hashlib
import struct
import subprocess
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base", "image", "overlay", "fdtoverlay", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--ramdisk", type=Path, help="Диагностический ramdisk в gzip")
    args = parser.parse_args()
    source = args.base.read_bytes()
    if source[:8] != b"ANDROID!":
        raise ValueError("Нет заголовка Android boot")
    ks, _, rs, _, ss, _, _, page, version, _ = struct.unpack_from("<10I", source, 8)
    if version != 2 or ss or not page or page & (page - 1):
        raise ValueError("Неподдерживаемый формат boot")
    align = lambda n: (n + page - 1) // page * page
    ram_off = page + align(ks)
    dt_off = ram_off + align(rs)
    dt_size = struct.unpack_from("<I", source, 1648)[0]
    table = source[dt_off:dt_off + dt_size]
    fields = list(struct.unpack_from(">8I", table))
    if fields[0] != 0xd7b7ab1e or fields[4] != 1 or fields[5] != 32:
        raise ValueError("Ожидалась таблица с одним FDT")
    entry_off = fields[3]
    size, offset = struct.unpack_from(">2I", table, entry_off)
    if offset + size > len(table):
        raise ValueError("FDT выходит за границы таблицы")
    if str(args.overlay) == "-":
        # Исходное дерево позволяет отделить сбой ядра от сбоя overlay.
        pass
    else:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base.dtb"
            patched = Path(tmp) / "patched.dtb"
            base.write_bytes(table[offset:offset + size])
            subprocess.run([str(args.fdtoverlay.resolve()), "-i", str(base),
                            "-o", str(patched), str(args.overlay.resolve())], check=True)
            dtb = patched.read_bytes()
        head = bytearray(table[:offset])
        struct.pack_into(">I", head, 4, offset + len(dtb))
        struct.pack_into(">I", head, entry_off, len(dtb))
        table = bytes(head) + dtb
    kernel = gzip.compress(args.image.read_bytes(), compresslevel=9, mtime=0)
    ram = args.ramdisk.read_bytes() if args.ramdisk else source[ram_off:ram_off + rs]
    header = bytearray(source[:page])
    struct.pack_into("<I", header, 16, len(ram))
    struct.pack_into("<I", header, 8, len(kernel))
    struct.pack_into("<I", header, 1648, len(table))
    digest = hashlib.sha1()
    for part in (kernel, ram, b"", b"", table):
        digest.update(part)
        digest.update(struct.pack("<I", len(part)))
    header[576:608] = digest.digest().ljust(32, b"\0")

    def padded(data):
        return data.ljust(align(len(data)), b"\0")

    result = bytes(header) + padded(kernel) + padded(ram) + padded(table)
    args.output.write_bytes(result)
    print(f"{args.output}: {len(result)} байт, SHA256 {hashlib.sha256(result).hexdigest()}")


if __name__ == "__main__":
    main()
