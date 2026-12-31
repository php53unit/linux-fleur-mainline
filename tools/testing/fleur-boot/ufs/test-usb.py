#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Испытание сервиса с изолированным ARM64 virt и синтетическим носителем."""
import argparse
import gzip
from hashlib import sha256
import os
from pathlib import Path
import socket
import runpy
import subprocess
import tempfile

from build import SD_UUID, boot, check, contents, tree, HCI, PHY, INFRA
from usb_client import backup, line, send, verify


def run(image, checker, out, cases):
    k, r, d = boot.unpack(image)
    check(boot.pack(image, k, r, d) == image, "boot v2")
    nodes = tree(d if d.startswith(b"\xd0\x0d\xfe\xed") else d[64:])
    check(all(nodes[key]["status"] == b"disabled\0" for key in (HCI, PHY, INFRA)), "DT")
    files = contents(r)
    check(not {"root-map", "handoff", "sd-root"} & files.keys(), "initramfs")
    # Отдельная проводка UART и virtio применяется только к тестовому архиву.
    # В virt консоль ядра и ttyGS0 делят UART. Ошибки insmod не входят в протокол USB.
    files["init"] = (0o100755, files["init"][1].replace(b"<>/dev/ttyGS0 >&0",
                                                      b"<>/dev/ttyGS0 >&0 2>/run/console"))
    files["usb-open"] = (0o100600, b"""ln -s /dev/ttyAMA0 /dev/ttyGS0
stty -F /dev/ttyAMA0 raw -echo
echo 0 >/proc/sys/kernel/printk
""")
    files["card-identity"] = (0o100600, b"test -b /dev/vda\n")
    setup = b"""set -eu
ln -s /dev/vda /dev/mmcblk0
ln -s /dev/vda /dev/mmcblk0p1
blockdev --setro /dev/mmcblk0p1
sh /sd-check
"""
    files["sd-prepare"] = (0o100600, setup)
    (out / "Image").write_bytes(gzip.decompress(k))
    archive = runpy.run_path(str(Path(__file__).with_name("build-usb.py")))["service_archive"]
    (out / "ram.gz").write_bytes(archive(files, boot.entries(gzip.decompress(r))[0]))
    src = out / "source"
    src.mkdir()
    (src / "test").write_bytes(os.urandom(1048576))
    disk = out / "sd"
    with disk.open("xb") as f:
        f.truncate(20 << 20)
    for case in cases:
        subprocess.run(["mkfs.ext4", "-q", "-b", "4096", "-d", src, "-U",
                        "random" if case == "uuid" else SD_UUID, disk], check=True)
        before = sha256(disk.read_bytes()).digest()
        suffix = "_b" if case == "slot" else "_a"
        cmd = [os.getenv("QEMU", "qemu-system-aarch64"), "-machine", "virt", "-cpu", "cortex-a76",
               "-m", "768", "-nic", "none", "-no-reboot", "-display", "none", "-monitor", "none",
               "-serial", "unix:" + str(out / "sock"), "-kernel", out / "Image",
               "-initrd", out / "ram.gz", "-drive", "file=" + str(disk) +
               ",format=raw,if=none,id=disk", "-device", "virtio-blk-device,drive=disk",
               "-append", f"console=ttyAMA0 rdinit=/init panic=-1 quiet androidboot.slot_suffix={suffix}"]
        path = out / "sock"
        path.unlink(missing_ok=True)
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(path))
            listener.listen(1)
            listener.settimeout(10)
            with subprocess.Popen(cmd) as proc:
                try:
                    conn, _ = listener.accept()
                    conn.settimeout(35)
                    with conn, conn.makefile("rwb", buffering=65536) as stream:
                        class Port:
                            readline = stream.readline
                            read = stream.read
                            def write(self, message):
                                stream.write(message)
                                stream.flush()
                        port = Port()
                        while True:
                            msg = stream.readline(1024)
                            check(msg and b"Kernel panic" not in msg, "boot")
                            if b"MIEL USB READY" in msg or b"MIEL STOP" in msg:
                                break
                        if case == "slot":
                            check(b"STOP slot" in msg, "slot")
                        else:
                            check(b"MIEL USB READY" in msg, "service")
                            send(port, "STATUS")
                            check(line(port) == "MIEL SERVICE A idle", "idle")
                            send(port, "COPY")
                            check(line(port) == "MIEL DENIED", "copy before SD")
                            if case == "ufs":
                                send(port, "UFS")
                                check(line(port) == "MIEL UFS PREPARE", "prepare")
                                check(line(port) == "MIEL ERROR UFS", "отказ на чужой плате")
                                send(port, "SD")
                                check(line(port) == "MIEL DENIED", "SD during UFS")
                            if case == "uuid":
                                send(port, "SD")
                                check(line(port) == "MIEL SD PREPARE", "prepare")
                                check(line(port) == "MIEL ERROR SD", "uuid")
                            if case == "good":
                                target = out / "test.pcl.zst"
                                backup(port, target, checker)
                                send(port, "UFS")
                                check(line(port) == "MIEL DENIED", "UFS during SD")
                                with target.open("r+b") as f:
                                    f.seek(150000)
                                    f.write(b"corrupt")
                                try:
                                    verify(target, checker)
                                except ValueError:
                                    pass
                                else:
                                    raise ValueError("принят испорченный архив")
                finally:
                    proc.terminate()
                    proc.wait(10)
        check(sha256(disk.read_bytes()).digest() == before, "носитель изменён")
        print("PASS", case, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("image", type=Path)
    p.add_argument("checker", type=Path)
    p.add_argument("cases", nargs="*")
    args = p.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        run(args.image.read_bytes(), args.checker, Path(folder), args.cases or ["slot", "uuid", "good", "ufs"])
