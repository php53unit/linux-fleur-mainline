#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Собрать отдельный boot v2, сохранив initramfs и заменив только PWRAP и DTB."""
import argparse
import gzip
import importlib.util
from pathlib import Path
import re
import subprocess
import struct
import tempfile

LAB = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("boot352", LAB.parent / "fleur-wifi/boot352.py")
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unpack_tree(data):
    # В boot Miel хранится таблица DT с одной записью.
    require(len(data) >= 64, "короткая таблица DT")
    magic, total, header, entry, count, offset, _, version = struct.unpack_from(">8I", data)
    require((magic, total, header, entry, count, offset, version) ==
            (0xd7b7ab1e, len(data), 32, 32, 1, 32, 0), "формат таблицы DT")
    size, start = struct.unpack_from(">2I", data, offset)
    require(start == 64 and start + size == len(data), "границы DTB")
    return data[start:], data[:start]


def pack_tree(tree, header):
    prefix = bytearray(header)
    struct.pack_into(">I", prefix, 4, len(prefix) + len(tree))
    struct.pack_into(">I", prefix, 32, len(tree))
    return bytes(prefix) + tree


def prepare_wifi(files):
    """Дождаться привязки поставщиков до запуска CONNSYS."""
    attrs, init = files["init"]
    old_load = b'    insmod /miel-wifi-resources.ko || echo "MIEL-WIFI-RESOURCES UNAVAILABLE" >/dev/console\n'
    old_start = b'    /start407 || echo "MIEL407 START FAILED" >/dev/console'
    require(init.count(old_load) == 1 and init.count(old_start) == 1, "порядок Wi-Fi")
    init = init.replace(old_load, b"").replace(old_start, b"""    if /wait-wifi-resources; then
        /start407 || echo "MIEL407 START FAILED" >/dev/console
    else
        echo "MIEL-WIFI RESOURCES_UNAVAILABLE" >/dev/console
    fi""")
    attrs = attrs.copy()
    attrs[6] = len(init)
    files["init"] = attrs, init
    name = "wait-wifi-resources"
    script = (LAB / "wait-wifi-resources.sh").read_bytes()
    require(name not in files and "start407" in files, "скрипт Wi-Fi")
    attrs = files["start407"][0].copy()
    attrs[0] = max(entry[0][0] for entry in files.values()) + 1
    attrs[6], attrs[11] = len(script), len(name) + 1
    files[name] = attrs, script


def build(reference, image, pwrap, dtc, fdtoverlay):
    source = reference.read_bytes()
    old_kernel, old_ram, old_dt = boot.unpack(source)
    require(boot.pack(source, old_kernel, old_ram, old_dt) == source, "контрольная сумма исходного образа")
    require(old_kernel[:2] == b"\x1f\x8b" and
            b"Linux version 6.18.71-fleur " in gzip.decompress(old_kernel), "исходное ядро")
    kernel = image.read_bytes()
    require(kernel[56:60] == b"ARMd" and b"Linux version 6.18.71-fleur " in kernel, "новое ядро")
    module = pwrap.read_bytes()
    require(module[:6] == b"\x7fELF\x02\x01" and module[16:20] == b"\x01\x00\xb7\x00", "архитектура PWRAP")
    for token in (b"vermagic=6.18.71-fleur ", b"name=miel_pwrap\0",
                  b"parmtype=power_key:bool\0", b"miel_pwrap_md1_rail411_prepare\0",
                  b"miel_audio_start"):
        require(token in module, "нет признака модуля " + token.decode(errors="replace"))
    files, tail = boot.entries(gzip.decompress(old_ram))
    require("miel-pwrap.ko" in files and b"insmod /miel-pwrap.ko power_key=1" in files["init"][1],
            "порядок загрузки PWRAP")
    attrs, old_module = files["miel-pwrap.ko"]
    require(attrs[4] == 1 and attrs[12] == 0 and b"name=miel_pwrap\0" in old_module, "запись PWRAP")
    attrs[6] = len(module)
    files["miel-pwrap.ko"] = attrs, module
    prepare_wifi(files)
    raw = b"".join(boot.record(name, *entry) for name, entry in files.items())
    raw += boot.record("TRAILER!!!", tail, b"")
    ram = gzip.compress(raw.ljust(boot.align(len(raw), 512), b"\0"), mtime=0)
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = (Path(tmp) / name for name in ("source.dtb", "audio.dtb"))
        source_tree, table = unpack_tree(old_dt)
        src.write_bytes(source_tree)
        subprocess.run([str(LAB / "build-dtb.py"), str(src), str(dst),
                        "--dtc", dtc, "--fdtoverlay", fdtoverlay], check=True)
        tree = pack_tree(dst.read_bytes(), table)
    header = bytearray(source[:2048])
    struct.pack_into("<I", header, 1648, len(tree))
    result = boot.pack(header, gzip.compress(kernel, mtime=0), ram, tree)
    new_kernel, new_ram, new_dt = boot.unpack(result)
    require(gzip.decompress(new_kernel) == kernel and new_dt == tree, "ядро или DTB")
    require(boot.entries(gzip.decompress(new_ram)) == (files, tail), "initramfs")
    require(boot.pack(result, new_kernel, new_ram, new_dt) == result and len(result) <= 0x4000000,
            "контрольная сумма или размер")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "image", "pwrap", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--dtc", default="dtc")
    parser.add_argument("--fdtoverlay", default="fdtoverlay")
    args = parser.parse_args()
    data = build(args.reference, args.image, args.pwrap, args.dtc, args.fdtoverlay)
    with args.output.open("xb") as out:
        out.write(data)
    print("Экспериментальный образ:", args.output, len(data))
