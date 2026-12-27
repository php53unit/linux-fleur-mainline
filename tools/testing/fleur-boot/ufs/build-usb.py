#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Сервисный boot_a. Для сборки нужны распакованные пакеты Debian arm64."""
import argparse
from hashlib import sha256
import os
from pathlib import Path

from build import HERE, DONOR, boot, check, contents
import gzip


def service_archive(files, original):
    raw = bytearray()
    # Для консоли важны major и minor. Используем заголовки newc рабочего B.
    for ino, (name, (mode, data)) in enumerate(files.items(), 10000):
        fields = [ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name)+1, 0]
        if name in original:
            fields = original[name][0].copy()
            fields[6] = len(data)
        raw.extend(boot.record(name, fields, data))
    raw.extend(boot.record("TRAILER!!!", [0]*11 + [11, 0], b""))
    return gzip.compress(raw.ljust(boot.align(len(raw), 512), b"\0"), mtime=0, compresslevel=6)


def make(donor, modules, deps):
    source = donor.read_bytes()
    check(sha256(source).hexdigest() == DONOR, "ожидается B #7")
    kernel, ram, dt = boot.unpack(source)
    original = boot.entries(gzip.decompress(ram))[0]
    old = contents(ram)
    files = {s: old[s] for s in ("bin", "dev", "sys", "proc", "tmp", "run", "dev/console",
                                 "bin/busybox", "bin/sh")}
    for name in ("check", "platform"):
        files[name] = (0o100600, (HERE / (name + ".sh")).read_bytes())
    clocks = (modules / "miel-ufs-clocks.ko").read_bytes()
    check(b"name=miel_ufs_clocks\0" in clocks and b"vermagic=6.18.71-fleur " in clocks, "clock")
    files["miel-ufs-clocks.ko"] = (0o100600, clocks)
    for name in ("miel-usb-clocks.ko", "miel-sd.ko", "miel-pwrap.ko"):
        files[name] = old[name]
    starter = (modules / "miel-ufs-start.ko").read_bytes()
    check(b"name=miel_ufs_start\0" in starter and b"vermagic=6.18.71-fleur " in starter, "start")
    files["miel-ufs-start.ko"] = (0o100600, starter)
    # Переносим проверенную раннюю последовательность до запуска служб Debian.
    early, sep, _ = old["init"][1].partition(b"mkdir -p /run/sshd")
    check(sep and b"insmod /miel-usb-clocks.ko" in early and
          b"miel-pwrap" not in early and b"slot_suffix" not in early, "ранний init")
    guard = (HERE / "init").read_bytes()
    start = guard.index(b"# ", guard.index(b"mount -t tmpfs"))
    end = guard.index(b"start_platform || stop platform")
    files["init"] = (old["init"][0], early + b"""
set +e
echo 0 >/proc/sys/kernel/panic
miel_boot_stage usb
sh /usb-open || { echo 'MIEL USB FAILED'; while :; do sleep 300; done; }
stop() {
    while :; do echo "MIEL STOP $1" >/dev/ttyGS0; sleep 2; done
}
""" + guard[start:end] + b"""
echo 'MIEL USB READY'
while :; do
    sh /usb-service <>/dev/ttyGS0 >&0
    sleep 1
done
""")
    # Используем только сверку CID и геометрии, проверка слота уже была в PID 1.
    _, sep, identity = old["check-card"][1].partition(b"m=/sys/block/mmcblk0\n")
    check(sep and b"sha256sum $m/device/cid" in identity and b"999741440" in identity, "SD")
    files["card-identity"] = (0o100600, b"set -eu\n" + sep + identity)
    for name in ("usb-open", "sd-prepare", "sd-check", "usb-copy", "usb-service", "usb-ufs"):
        files[name] = (0o100600, (HERE / (name + ".sh")).read_bytes())
    files["lib"] = (0o40755, b"")
    for name in ("libc.so.6", "libgcc_s.so.1", "libext2fs.so.2", "libcom_err.so.2",
                 "libncursesw.so.6", "libtinfo.so.6", "ld-linux-aarch64.so.1", "libcrypto.so.3"):
        folder = "usr/lib" if name == "libcrypto.so.3" else "lib"
        files["lib/" + name] = (0o100755, (deps / folder / "aarch64-linux-gnu" / name).read_bytes())
    files["bin/partclone.ext4"] = (0o100755, (deps / "usr/sbin/partclone.extfs").read_bytes())
    check("root-map" not in files and "sd-root" not in files, "только диагностика")
    result = boot.pack(source, kernel, service_archive(files, original), dt)
    k, r, d = boot.unpack(result)
    check(k == kernel and contents(r) == files and d == dt and
          boot.pack(result, k, r, d) == result, "контроль образа")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("donor", "modules", "deps", "output"):
        p.add_argument(key, type=Path)
    args = p.parse_args()
    blob = make(args.donor, args.modules, args.deps)
    with open(args.output, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as out:
        out.write(blob)
    print("MIEL-USB-A", len(blob), sha256(blob).hexdigest())
