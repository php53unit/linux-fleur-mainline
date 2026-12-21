"""Проверка образа, зависимостей, USB-кадров гостя и запрета ложного успеха."""
from hashlib import sha256
import gzip
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile
import termios
import time
from concurrent.futures import ThreadPoolExecutor

from boot352 import entries, unpack
from diagnose354 import images
from lk355 import require
from receive345 import receive, valid

archive, image, build, guest = map(Path, sys.argv[1:5])
version = int(sys.argv[5]) if len(sys.argv) > 5 else 407
require(version in (407, 408), "version")
images(archive, image, version)
files = entries(gzip.decompress(unpack(image.read_bytes())[1]))[0]
available = {line.split()[1] for line in (build / "Module.symvers").read_text().splitlines()
             if line.split()[2] == "vmlinux"}
modules = ("miel-usb-clocks miel-pwrap miel-wmt-memory miel-consys-preflight miel-spm-diag "
           "miel-sspm-link miel-sspm-ctrl miel-wifi-resources prov391 miel-emi miel-diag "
           "wmt_build_in_adapter btif wmt_drv wmt_chrdev_wifi wlan_drv_gen4m conn405").split()
with tempfile.TemporaryDirectory(dir=image.parent) as tmp:
    for name in modules:
        path = Path(tmp) / (name + ".ko")
        path.write_bytes(files[path.name][1])
        rows = subprocess.check_output(["aarch64-linux-gnu-nm", str(path)], text=True).splitlines()
        missing = {r.split()[1] for r in rows if r.strip().startswith("U ")} - available
        require(not missing, f"{name} {missing}")
        available.update(r.split("__ksymtab_")[-1] for r in rows if "__ksymtab_" in r)
print(f"V{version}_IMPORTS_OK", len(modules))


def check_usb(frame):
    require(valid(frame), "invalid frame")
    data = frame.split(b" sha256=", 1)[0]
    # Проверяем разбор, даже если отправитель пересчитал SHA после подмены.
    for bad in (data + b" scan=ok:2", data.replace(b"slot=B", b"slot=A"),
                data.replace(b"owner=", b"x=")):
        require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "forged state")
    scanned = data.replace(b"scan=skipped", b"scan=ok:1")
    require(valid(scanned + b" sha256=" + sha256(scanned).hexdigest().encode())
            == (b"owner=wlan0:0:1" in data), "scan state")
    if version == 408 and b"owner=wlan0:0:1" in data:
        for proof in (b"5:4:unproven", b"4:4:reject4", b"5:3:reject4", b"0:0:idle"):
            bad = data.replace(b"5:4:reject4", proof)
            require(not valid(bad + b" sha256=" + sha256(bad).hexdigest().encode()), "lock")
    master, slave = pty.openpty()
    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(receive, slave, 4, f"MIEL{version} ".encode())
            for _ in range(150):
                if not termios.tcgetattr(slave)[3] & termios.ICANON:
                    break
                time.sleep(0.01)
            for i in range(0, len(frame), 73):
                os.write(master, frame[i:i + 73])
            os.write(master, b"\r\n")
            require(future.result() == frame, "PTY")
    finally:
        os.close(master)
        os.close(slave)


modes = ["ok", "emi27", "lock", "replay", "timeout", "quarantine", "native", "duplicate"]
if version == 408:
    modes += ["gps", "emi18", "control", "torn", "denied", "wrong", "changed", "active"]
for mode in modes:
    path = (image.parent if mode == "native" else guest) / (mode + ".log")
    data = path.read_bytes()
    require(b"reboot: Power down" in data and b"Kernel panic" not in data, mode)
    frames = [l for l in data.splitlines() if l.startswith(f"MIEL{version} slot=".encode())]
    if mode == "duplicate":
        require(not frames and b"test=duplicate rc=1" in data, "duplicate")
        continue
    frame, = frames
    check_usb(frame)
    require(b" scan=skipped " in frame, mode)
    if mode == "ok":
        require(b"owner=wlan0:0:1" in frame and b"type managed" in data and
                b"MIEL407 MODEL" in data and b"V407_RESERVES_BLOCKED" in data, mode)
    elif mode == "quarantine":
        require(b"owner=quarantine:-117:1" in frame and b"V407_RESERVES_BLOCKED" in data, mode)
    else:
        require(b"V407_NETDEV" not in data, mode)
print(f"V{version}_REPORT_OK cases={len(modes)} pty={len(modes)-1}")
