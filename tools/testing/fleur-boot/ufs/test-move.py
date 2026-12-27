#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""UART вместо ACM, PCI UFS вместо платформенного HCI. Только временные файлы."""
import argparse
import gzip
from hashlib import sha256
import os
from pathlib import Path
import runpy
import socket
import subprocess
import tempfile

from build import HERE, boot, check, contents
from build_move import pinned, pack_ram
from move_client import manifest, transfer
from usb_client import send, line

board = runpy.run_path(str(HERE / "test.py"))
write_gpt = board["write_gpt"]
START, LENGTH, DISK = 160 << 20, (64 << 20) + 4096, 240 << 20
write_gpt.__globals__.update(START=START, LENGTH=LENGTH, DISK=DISK)
MAP = f"MIEL-UFS MAP {board['PART']} {START//512} {LENGTH//512} {DISK//512}\n".encode()


def run(image, kernel, folder, case):
    _, r, _ = boot.unpack(image)
    files = contents(r)
    target, disk = folder / "target.ext4", folder / "ufs.raw"
    with target.open("xb") as f:
        f.truncate(LENGTH)
    # Проверяем также двоичные данные, не только нули и служебные блоки ext4.
    payload = folder / "source"
    payload.mkdir()
    (payload / "binary").write_bytes(os.urandom(256 << 10) + bytes(range(256)) * 18000)
    subprocess.run(["mkfs.ext4", "-q", "-b", "4096", "-d", payload,
                    "-U", board["FS"], target], check=True)
    hashes = manifest(target)
    files.update(pinned(MAP, hashes))
    # Выступы разметки, середина и самый конец целевого раздела заполнены данными.
    with disk.open("xb") as f:
        f.truncate(DISK)
        write_gpt(f, case)
        for off in [1 << 20, 65 << 20, START-4096, START, START+(16 << 20),
                    START+LENGTH-4096, START+LENGTH]:
            f.seek(off)
            f.write(os.urandom(4096))
    before = disk.read_bytes()
    files["platform"] = (0o100600, board["PLATFORM"])
    files["usb-ufs"] = (0o100600, b"""set -eu
echo 'MIEL UFS PREPARE'
sh /check
echo 'MIEL UFS COMPLETE'
""")
    # Сохраняем проверку слота и весь путь переноса. UART эмулирует линию данных.
    start = files["init"][1]
    start = start[start.index(b"stop() {"):]
    files["init"] = (0o100755, b"""#!/bin/busybox sh
export PATH=/bin
/bin/busybox mount -t proc proc /proc
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
mount -t sysfs sysfs /sys
mount -t tmpfs tmpfs /run
echo 0 >/proc/sys/kernel/printk
ln -s /dev/ttyAMA0 /dev/ttyGS0
stty -F /dev/ttyAMA0 raw -echo
""" + start)
    ram = folder / "move.gz"
    ram.write_bytes(pack_ram(files, boot.entries(gzip.decompress(r))[0]))
    sock = folder / "line"
    cmd = [os.environ.get("QEMU", "qemu-system-aarch64"), "-machine", "virt", "-m", "768",
           "-cpu", "cortex-a76", "-no-reboot", "-display", "none", "-nic", "none",
           "-serial", "unix:" + str(sock), "-monitor", "none", "-kernel", str(kernel),
           "-initrd", str(ram), "-append", "console=ttyAMA0 rdinit=/init panic=-1 quiet androidboot.slot_suffix=_a",
           "-device", "ufs,id=ufs0,serial=FLEURTEST", "-drive",
           "file=" + str(disk) + ",if=none,id=u0,format=raw,discard=unmap",
           "-device", "ufs-lu,drive=u0,lun=0"]
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(sock))
        listener.listen(1)
        listener.settimeout(12)
        with subprocess.Popen(cmd) as proc:
            try:
                conn, _ = listener.accept()
                conn.settimeout(90)
                with conn, conn.makefile("rwb", buffering=65536) as stream:
                    class Port:
                        readline = stream.readline
                        def write(self, msg):
                            stream.write(msg)
                            stream.flush()
                            return len(msg)
                    port = Port()
                    for _ in range(512):
                        msg = stream.readline(1024)
                        check(msg and b"Kernel panic" not in msg, "boot")
                        if b"MIEL USB READY" in msg:
                            break
                    else:
                        raise ValueError("нет ответа init " + repr(msg[:120]))
                    tag = sha256(hashes).hexdigest()[:32]
                    def expect(wanted):
                        got = line(port)
                        check(got == wanted, f"{case} expected {wanted}, got {got}")
                    send(port, "LOAD " + tag)
                    expect("MIEL DENIED")
                    send(port, "UFS")
                    expect("MIEL UFS PREPARE")
                    actual = line(port)
                    check(actual.startswith("MIEL-UFS MAP "), actual)
                    expect("MIEL UFS COMPLETE")
                    send(port, "LOAD " + tag)
                    expect("MIEL DENIED")
                    if case in ("wrong-gpt", "size"):
                        send(port, "TEST")
                        expect("MIEL FAIL layout")
                        expect("MIEL ERROR TEST")
                        send(port, "LOAD " + tag)
                        expect("MIEL DENIED")
                    else:
                        transfer(port, "test")
                        send(port, "LOAD " + tag)
                        expect("MIEL DENIED")
                        with target.open("rb") as source:
                            transfer(port, "probe", source, hashes)
                        send(port, "LOAD " + "f"*32)
                        expect("MIEL DENIED")
                        if case == "bad":
                            send(port, "LOAD " + tag)
                            expect("MIEL GET 0 0 16384")
                            bad = (b"\0"*11 + b"\1X").ljust(16384-32, b"\0")
                            port.write(bad + sha256(bad).digest())
                            check(line(port).startswith("MIEL FAIL zstd"), "повреждение данных")
                            expect("MIEL ERROR LOAD")
                            send(port, "LOAD " + tag)
                            expect("MIEL DENIED")
                            transfer(port, "test")
                        elif case == "ok":
                            class Loss:
                                readline = port.readline
                                faults = 2
                                def write(self, frame):
                                    if len(frame) >= 480 and self.faults:
                                        if self.faults == 2:
                                            port.write(frame[:len(frame)//2])
                                        else:
                                            port.write(frame[:-1] + bytes([frame[-1] ^ 1]))
                                        self.faults -= 1
                                        return len(frame)
                                    return port.write(frame)
                            test_port = Loss()
                            with target.open("rb") as source:
                                transfer(test_port, "install", source, hashes)
                            check(test_port.faults == 0, "ошибки не инжектированы")
                            transfer(port, "verify")
                            send(port, "LOAD " + tag)
                            expect("MIEL DENIED")
                        else:
                            raise ValueError(case)
            finally:
                proc.terminate()
                proc.wait(10)
    after = disk.read_bytes()
    if case == "ok":
        check(before[:START] == after[:START] and before[START+LENGTH:] == after[START+LENGTH:],
              "изменены соседние разделы")
        check(after[START:START+LENGTH] == target.read_bytes(), "не совпал раздел")
    else:
        check(before == after, "изменён диск")
    print("PASS", case, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    p.add_argument("kernel", type=Path)
    p.add_argument("cases", nargs="*")
    args = p.parse_args()
    for test in args.cases or ["wrong-gpt", "size", "bad", "ok"]:
        with tempfile.TemporaryDirectory() as tmp:
            run(args.image.read_bytes(), args.kernel, Path(tmp), test)
