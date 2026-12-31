#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Собрать boot Miel с проверенным заводским набором усилителя в initramfs."""
import argparse
import gzip
import hashlib
import importlib.util
from pathlib import Path
import struct
import tempfile

LAB = Path(__file__).resolve().parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


boot = load("boot352", LAB.parent / "fleur-wifi/boot352.py")
pack = load("pack_audio", LAB / "pack-audio.py")
overlay = load("speaker_dtb", LAB / "build-speaker-dtb.py")
PIN = "bfeb27740a39de22e576efdb46885f38896fa48b90bf335cbfc4718057555425"
FIRMWARE = "6b3f7f21e604d4bbacde56ac430d16ba7507d22c86229767b2f33e4d8bfd4a25"


def build(reference, image, firmware):
    source, kernel, fw = (p.read_bytes() for p in (reference, image, firmware))
    if hashlib.sha256(source).hexdigest() != PIN or hashlib.sha256(fw).hexdigest() != FIRMWARE:
        raise ValueError("неверный исходный образ или набор K7S")
    if kernel[56:60] != b"ARMd" or b"Linux version 6.18.71-fleur " not in kernel:
        raise ValueError("неверное ядро")
    old_kernel, ram, old_dt = boot.unpack(source)
    if boot.pack(source, old_kernel, ram, old_dt) != source:
        raise ValueError("контрольная сумма исходного образа")
    files, tail = boot.entries(gzip.decompress(ram))
    name = "lib/firmware/miel/fs1815.fsm"
    directory = "lib/firmware/miel"
    if name in files or directory in files or "lib/firmware" not in files:
        raise ValueError("неожиданная структура initramfs")
    inode = max(e[0][0] for e in files.values()) + 1
    attrs = files["lib/firmware"][0].copy()
    attrs[0], attrs[6], attrs[11] = inode, 0, len(directory) + 1
    files[directory] = attrs, b""
    attrs = files["init"][0].copy()
    attrs[0], attrs[1], attrs[4] = inode + 1, 0o100644, 1
    attrs[6], attrs[11] = len(fw), len(name) + 1
    files[name] = attrs, fw
    raw = b"".join(boot.record(n, *e) for n, e in files.items())
    raw += boot.record("TRAILER!!!", tail, b"")
    new_ram = gzip.compress(raw.ljust(boot.align(len(raw), 512), b"\0"), mtime=0)
    tree, header = pack.unpack_tree(old_dt)
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = (Path(tmp) / n for n in ("source.dtb", "speaker.dtb"))
        src.write_bytes(tree)
        overlay.build(src, dst)
        new_dt = pack.pack_tree(dst.read_bytes(), header)
    h = bytearray(source[:2048])
    struct.pack_into("<I", h, 1648, len(new_dt))
    result = boot.pack(h, gzip.compress(kernel, mtime=0), new_ram, new_dt)
    k, r, d = boot.unpack(result)
    if (gzip.decompress(k) != kernel or boot.entries(gzip.decompress(r)) != (files, tail)
            or d != new_dt or len(result) > 0x4000000 or boot.pack(result, k, r, d) != result):
        raise ValueError("проверка образа не пройдена")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "image", "firmware", "output"):
        p.add_argument(name, type=Path)
    args = p.parse_args()
    result = build(args.reference, args.image, args.firmware)
    with args.output.open("xb") as f:
        f.write(result)
    print(hashlib.sha256(result).hexdigest(), len(result))
