#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверка ядра и initramfs из конечного образа без дисков, сети и запуска радио."""
import argparse
import gzip
import os
from pathlib import Path
import selectors
import subprocess
import tempfile
import time

from pack import RELEASE, check, unpack, pack

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("boot", type=Path)
args = parser.parse_args()
boot = args.boot.read_bytes()
kernel, ram, dt = unpack(boot)
check(pack(boot, kernel, ram, dt) == boot, "проверка boot v2")
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "Image").write_bytes(gzip.decompress(kernel))
    (root / "initramfs.gz").write_bytes(ram)
    command = [os.environ.get("QEMU", "qemu-system-aarch64"), "-machine", "virt",
               "-cpu", "cortex-a76", "-nic", "none", "-m", "768", "-nographic",
               "-no-reboot", "-kernel", "Image", "-initrd", "initramfs.gz",
               "-append", "console=ttyAMA0 rdinit=/bin/sh panic=-1"]
    with subprocess.Popen(command, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as guest:
        try:
            log = bytearray()
            sent = False
            end = time.monotonic() + 100
            with selectors.DefaultSelector() as poll:
                poll.register(guest.stdout, selectors.EVENT_READ)
                while time.monotonic() < end:
                    if not poll.select(1):
                        continue
                    block = os.read(guest.stdout.fileno(), 8192)
                    if not block:
                        break
                    log.extend(block)
                    if not sent and b"Run /bin/sh as init process" in log and b"# " in log[-140:]:
                        sent = True
                        # Проверяем код возврата каждой команды. Маркер не повторяет эхо ввода.
                        guest.stdin.write((
                            "set -e\n"
                            f'test "$(/bin/busybox uname -r)" = {RELEASE}\n'
                            "for f in /init /check-card /start407 /sd-root /sd-handoff410; "
                            'do /bin/sh -n "$f"; done\n'
                            "echo FLEUR_BOOT_$(/bin/busybox uname -r)_OK\n"
                            "/bin/busybox poweroff -f\n").encode())
                        guest.stdin.flush()
            check(guest.poll() is not None or guest.wait(timeout=5) == 0, "выход QEMU")
            check(guest.returncode == 0 and f"FLEUR_BOOT_{RELEASE}_OK".encode() in log
                  and b"Kernel panic" not in log, "проверка не пройдена, последние строки " +
                  log[-700:].decode(errors="replace"))
        finally:
            if guest.poll() is None:
                guest.kill()
                guest.wait()
print("FLEUR_BOOT_QEMU_OK", RELEASE)
