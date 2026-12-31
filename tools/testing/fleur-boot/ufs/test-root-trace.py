#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверить завершение USB-журнала на ядре и BusyBox из готового образа A."""
import argparse
import gzip
import os
from pathlib import Path
import subprocess
import tempfile

from build import HERE, archive, boot, check, contents


PREPARE = b"""#!/bin/busybox sh
set -eu
export PATH=/bin
umask 077
busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
busybox mount -t proc proc /proc
busybox mount -t sysfs sysfs /sys
busybox --install -s /bin
mount -t configfs configfs /sys/kernel/config
mount -t tmpfs tmpfs /run
find_writer() {
    for proc in /proc/[0-9]*; do
        [ "$(cat "$proc/comm" 2>/dev/null)" = tail ] || continue
        [ "$(readlink "$proc/fd/1" 2>/dev/null)" = /dev/ttyGS0 ] || continue
        echo "${proc##*/}"
    done
}
"""

# Проверяем именно открытый порт. При повторе должен появиться другой процесс.
OPENED = b"""
sleep 1
old=$(find_writer)
test -n "$old"
echo MIEL-TEST-OPEN
"""
RETRY = b"""
kill "$old"
sleep 2
new=$(find_writer)
test -n "$new" && test "$old" != "$new" || exit 1
echo MIEL-TEST-REOPEN
"""
# Снова создаём тот же gadget, как это делает служба Debian.
FINISH = b"""
test ! -d /sys/kernel/config/usb_gadget/miel
test ! -c /dev/ttyGS0
test -z "$(find_writer)"
sh /usb-again
test -c /dev/ttyGS0
echo MIEL-TEST-REUSE
poweroff -f
sleep 20
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    kernel, ram, _ = boot.unpack(args.image.read_bytes())
    files = contents(ram)
    init = files["init"][1]
    start = (HERE / "root-trace-start.sh").read_bytes()
    end = (HERE / "root-trace-end.sh").read_bytes()
    check(init.count(start) == init.count(end) == 1 and init.index(start) < init.index(end),
          "образ не соответствует исходникам диагностики")
    usb = files["usb-open"][1]
    # На virt нет контроллера MUSB. Оставляем настоящие configfs, ACM и ttyGS0.
    setup = b"set -eu\n" + usb[usb.index(b"g=/sys/kernel/config/"):usb.index(b'echo "${node##*/}" >UDC')]
    guest = {n: (0o40755, b"") for n in ("bin", "dev", "proc", "sys", "run")}
    guest["bin/busybox"] = files["bin/busybox"]
    guest["usb-again"] = (0o100600, setup)
    with tempfile.TemporaryDirectory(prefix="miel-trace-") as directory:
        image = Path(directory) / "Image"
        image.write_bytes(gzip.decompress(kernel))
        ramdisk = Path(directory) / "ram.gz"
        for case, probe in (("open", OPENED), ("retry", OPENED + RETRY), ("absent", b"")):
            guest["usb-open"] = (0o100600, setup if probe else b"exit 1\n")
            guest["init"] = (0o100755, PREPARE + start + probe + end + FINISH)
            ramdisk.write_bytes(archive(guest))
            cmd = [os.getenv("QEMU", "qemu-system-aarch64"), "-machine", "virt",
                   "-cpu", "cortex-a76", "-m", "768", "-nic", "none", "-nographic",
                   "-no-reboot", "-kernel", image, "-initrd", ramdisk,
                   "-append", "console=ttyAMA0 rdinit=/init panic=-1 loglevel=4"]
            result = subprocess.run(cmd, timeout=30, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, errors="replace")
            log = result.stdout
            check(result.returncode == 0 and "MIEL-TEST-REUSE" in log and
                  ("MIEL TRACE CLOSED" in log) == bool(probe) and
                  ("MIEL TRACE USB UNAVAILABLE" in log) == (case == "absent") and
                  ("MIEL-TEST-REOPEN" in log) == (case == "retry") and
                  "CLEANUP FAILED" not in log and "Kernel panic" not in log,
                  case + "\n" + log[-1300:])
            print(case, "MIEL-TEST-REUSE", flush=True)


if __name__ == "__main__":
    main()
