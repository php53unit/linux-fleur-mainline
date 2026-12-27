#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Сборка A для проверки UFS и однократного переноса конкретной копии Debian."""
import argparse
import gzip
from hashlib import sha256
import os
from pathlib import Path
import runpy
import struct

from build import HERE, boot, check, contents, root_map
from move_client import BLOCK
from slot_a import CAM, TYPEC, tree

SERVICE = "576da36c8724eb80bfe70b53c8bfa9459878ca5e69301247f74f749916f959de"
pack_ram = runpy.run_path(str(HERE / "build-usb.py"))["service_archive"]


def pinned(layout, hashes):
    count = (int(layout.split()[4]) * 512 + BLOCK - 1) // BLOCK
    check(len(hashes) == 32 * count, "длина таблицы SHA-256")
    return {"move.map": (0o100400, layout),
            "move.hashes": (0o100400, hashes),
            "move.tag": (0o100400, sha256(hashes).hexdigest()[:32].encode() + b"\n")}


def make(base, folder):
    check(sha256(base).hexdigest() == SERVICE, "требуется проверенный сервис A v3")
    _, ram, dt = boot.unpack(base)
    old = contents(ram)
    nodes = tree(dt)
    check(CAM in nodes and TYPEC in nodes, "проверка базового DTB")
    raw = (folder / "kernel/arch/arm64/boot/Image").read_bytes()
    check(raw[56:60] == b"ARM\x64" and struct.unpack_from("<Q", raw, 8)[0] == 0 and
          b"Linux version 6.18.71-fleur " in raw and b"MT6781 UniPro local version" in raw,
          "ядро MT6781")
    layout = (folder / "map").read_bytes()
    root_map(layout.decode(), (folder / "root.uuid").read_text().strip())
    files = {s: old[s] for s in ("bin", "dev", "sys", "proc", "tmp", "run", "dev/console",
                                 "bin/busybox", "bin/sh", "init", "usb-open", "miel-usb-clocks.ko",
                                 "lib", "lib/libc.so.6", "lib/libcrypto.so.3", "lib/libgcc_s.so.1",
                                 "lib/ld-linux-aarch64.so.1")}
    files.update(pinned(layout, (folder / "move.hashes").read_bytes()))
    for name in ("miel-ufs-start", "miel-ufs-clocks"):
        ko = (folder / "mod" / (name + ".ko")).read_bytes()
        check(b"vermagic=6.18.71-fleur SMP preempt mod_unload aarch64\0" in ko and
              b"name=" + name.replace("-", "_").encode() + b"\0" in ko, name)
        files[name + ".ko"] = (0o100600, ko)
    check(b"mediatek,mt6781-ufshci\0" in files["miel-ufs-start.ko"][1], "тип контроллера")
    for name in ("move", "platform", "usb-ufs", "move-service"):
        key = "usb-service" if name == "move-service" else name
        files[key] = (0o100600, (HERE / (name + ".sh")).read_bytes())
    # В образ переноса не входит даже неактивный код монтирования корня.
    guard, marker, _ = (HERE / "check.sh").read_bytes().partition(b"[ -f /root-map ]")
    check(marker and b"MIEL-UFS MAP" in guard and b"setrw" not in guard, "инвентаризация")
    files["check"] = (0o100600, guard)
    lib = (folder / "zstd/usr/lib/aarch64-linux-gnu/libzstd.so.1").read_bytes()
    files["lib/libzstd.so.1"] = (0o100755, lib)
    files["move-io"] = (0o100755, (folder / "move-io").read_bytes())
    check(b"androidboot.slot_suffix=_a" in files["init"][1] and
          not {"root-map", "sd-root", "miel-sd.ko", "miel-pwrap.ko"} & files.keys(), "изоляция")
    k = gzip.compress(raw, mtime=0, compresslevel=9)
    r = pack_ram(files, boot.entries(gzip.decompress(ram))[0])
    result = boot.pack(base, k, r, dt)
    check(boot.unpack(result) == [k, r, dt] and contents(r) == files and
          boot.pack(result, k, r, dt) == result, "проверка boot v2")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("service", "folder", "output"):
        p.add_argument(key, type=Path)
    opts = p.parse_args()
    data = make(opts.service.read_bytes(), opts.folder)
    with open(opts.output, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(data)
    print("MIEL MOVE A", len(data), sha256(data).hexdigest())
