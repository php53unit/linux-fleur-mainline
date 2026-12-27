#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Обновить проверенный аудиообраз ядром и согласованной парой SSPM."""
import argparse
import gzip
import hashlib
import importlib.util
from pathlib import Path
import subprocess

lab = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("boot352", lab.parent / "fleur-wifi/boot352.py")
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)
PIN = "e380d27c86096ae0c82610179eef59ea5c5c231b17920a10697fbae5dceaad23"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def build(reference, kernel, sspm):
    source = reference.read_bytes()
    require(hashlib.sha256(source).hexdigest() == PIN, "исходный образ")
    old_kernel, ram, dt = boot.unpack(source)
    require(boot.pack(source, old_kernel, ram, dt) == source, "контрольная сумма")
    image = kernel.read_bytes()
    require(image[56:60] == b"ARMd" and b"Linux version 6.18.71-fleur " in image, "ядро")
    files, tail = boot.entries(gzip.decompress(ram))
    for name, module in (("miel-sspm-link", "miel_sspm_link"),
                         ("miel-sspm-ctrl", "miel_sspm_ctrl")):
        key = name + ".ko"
        data = (sspm / key).read_bytes()
        require(data[:4] == b"\x7fELF" and data[18:20] == b"\xb7\x00", key)
        require(b"vermagic=6.18.71-fleur " in data and
                ("name=" + module + "\0").encode() in data, "совместимость " + key)
        attrs = files[key][0].copy()
        attrs[6] = len(data)
        files[key] = attrs, data
    raw = b"".join(boot.record(name, *entry) for name, entry in files.items())
    raw += boot.record("TRAILER!!!", tail, b"")
    ram = gzip.compress(raw.ljust(boot.align(len(raw), 512), b"\0"), mtime=0)
    result = boot.pack(source, gzip.compress(image, mtime=0), ram, dt)
    new_kernel, new_ram, new_dt = boot.unpack(result)
    require(gzip.decompress(new_kernel) == image and new_dt == dt, "ядро или DTB")
    require(boot.entries(gzip.decompress(new_ram)) == (files, tail), "initramfs")
    require(len(result) <= 0x4000000 and
            boot.pack(result, new_kernel, new_ram, new_dt) == result, "размер или сумма")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("reference", "kernel", "sspm", "output"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    data = build(args.reference, args.kernel, args.sspm)
    with args.output.open("xb") as stream:
        stream.write(data)
    print("Образ", len(data), hashlib.sha256(data).hexdigest())
