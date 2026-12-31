#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Заменить ядро и DTB проверенного образа Miel для чтения ID усилителя."""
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
overlay = load("speaker_dtb", LAB / "build-speaker-id-dtb.py")
PIN = "bfeb27740a39de22e576efdb46885f38896fa48b90bf335cbfc4718057555425"


def build(reference, image):
    source = reference.read_bytes()
    if hashlib.sha256(source).hexdigest() != PIN:
        raise ValueError("неверный исходный образ")
    kernel, ram, old_tree = boot.unpack(source)
    if boot.pack(source, kernel, ram, old_tree) != source:
        raise ValueError("контрольная сумма исходного образа")
    new_kernel = image.read_bytes()
    if new_kernel[56:60] != b"ARMd" or b"Linux version 6.18.71-fleur " not in new_kernel:
        raise ValueError("неверное ядро")
    tree, header = pack.unpack_tree(old_tree)
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = (Path(tmp) / n for n in ("source.dtb", "speaker.dtb"))
        src.write_bytes(tree)
        overlay.build(src, dst)
        new_tree = pack.pack_tree(dst.read_bytes(), header)
    h = bytearray(source[:2048])
    struct.pack_into("<I", h, 1648, len(new_tree))
    result = boot.pack(h, gzip.compress(new_kernel, mtime=0), ram, new_tree)
    k, r, d = boot.unpack(result)
    if (gzip.decompress(k) != new_kernel or r != ram or d != new_tree
            or len(result) > 0x4000000 or boot.pack(result, k, r, d) != result):
        raise ValueError("проверка образа не пройдена")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "image", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = build(args.reference, args.image)
    with args.output.open("xb") as f:
        f.write(result)
    print(hashlib.sha256(result).hexdigest(), len(result))
