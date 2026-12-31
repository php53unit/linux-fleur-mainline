#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Только временные обычные файлы. QEMU с UFS PCI и GPT по 4096 байт."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from uuid import UUID
from zlib import crc32

from build import (HERE, DONOR, SD_UUID, archive, boot, build, check, contents,
                   root_map, sha256)

BLOCK = 4096
MIB = 1 << 20
GIB = 1024 * MIB
START, LENGTH, DISK = GIB, 107 * GIB, 110 * GIB
PART = "29732313-8510-477e-a365-928455ebd9d1"
FS = "dacbc279-e88d-47c9-890f-b8ee6b4f1221"
MAP = f"MIEL-UFS MAP {PART} {START//512} {LENGTH//512} {DISK//512}"
PLATFORM = b"""start_platform() {
    grep -aq 'linux,dummy-virt' /proc/device-tree/compatible
}
is_ufs() {
    case "$(readlink -f "$1")" in
        */host*/target*/*/block/sd*)
            test "$(cat /sys/class/scsi_host/host0/proc_name)" = ufshcd ;;
        *) return 1 ;;
    esac
}
finish() { poweroff -f; }
"""
SYSTEMD = b"""#!/bin/busybox sh
set -e
/bin/busybox grep -Eq '^/dev/sd[a-z]+59 / ext4 rw,' /proc/mounts
test -d /sys/class/block
test -c /dev/console
test -f /run/root-ready
for p in /dev/sd*[0-9]; do
    case "$p" in
        *59) ;;
        *) test "$(/bin/busybox blockdev --getro "$p")" = 1 ;;
    esac
done
echo test >/root-write
echo MIEL-UFS-TEST-PID1-OK
/bin/busybox poweroff -f
"""


def write_gpt(image, case):
    # sgdisk по умолчанию использует 512 байт для обычного файла. У UFS QEMU 4096.
    last = DISK // BLOCK - 1
    mbr = bytearray(512)
    struct.pack_into("<B3xII", mbr, 450, 0xee, 1, last)
    mbr[510:] = b"\x55\xaa"
    image.write(mbr)
    table = bytearray(128 * 128)
    part_id = UUID(FS if case == "wrong-gpt" else PART)
    for n, name, start, end in [
        (34, "boot_a", MIB, 65*MIB),
        (52, "boot_b" if case != "siblings" else "other", 65*MIB, 129*MIB),
        (58, "super", 129*MIB, START),
        (60 if case == "number" else 59, "data" if case == "label" else "userdata",
         START, START + LENGTH - (MIB if case == "size" else 0)),
    ]:
        ident = part_id if n >= 59 else UUID(int=n)
        struct.pack_into("<16s16sQQQ72s", table, (n-1)*128,
                         UUID("0fc63daf-8483-4772-8e79-3d69d8477de4").bytes_le,
                         ident.bytes_le, start//BLOCK, end//BLOCK-1, 0,
                         name.encode("utf-16le"))
    for pos, backup, array in [(1, last, 2), (last, 1, last-4)]:
        header = bytearray(struct.pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 0x10000,
                                      92, 0, 0, pos, backup, 6, last-5, UUID(int=42).bytes_le,
                                      array, 128, 128, crc32(table)))
        struct.pack_into("<I", header, 16, crc32(header))
        image.seek(pos * BLOCK)
        image.write(header)
        image.seek(array * BLOCK)
        image.write(table)


def fixture(directory, busybox, case):
    root = directory / "root"
    for d in ("dev", "proc", "run", "sys", "bin", "usr/lib/systemd", "etc"):
        (root / d).mkdir(parents=True)
    (root / "bin/busybox").write_bytes(busybox)
    (root / "bin/busybox").chmod(0o755)
    if case != "init":
        init = root / "usr/lib/systemd/systemd"
        init.write_bytes(SYSTEMD)
        init.chmod(0o755)
    if case not in ("marker", "firstbad", "journal-unmarked"):
        (root / ".miel-ufs-ready").write_text(FS + "\n")
    fstab = SD_UUID if case == "fstab" else FS
    (root / "etc/fstab").write_text(f"UUID={fstab} / ext4 defaults 0 1\n")
    # Миниатюрная ФС внутри разреженного раздела, без loop и mount на хосте.
    fs = directory / "fixture.ext4"
    with fs.open("xb") as file:
        file.truncate(32 * MIB)
    subprocess.run(["mkfs.ext4", "-q", "-b", str(BLOCK), "-U",
                    SD_UUID if case == "uuid" else FS, "-d", root, fs], check=True)
    if case in ("journal", "journal-unmarked"):
        subprocess.run(["debugfs", "-w", "-R", "feature needs_recovery", fs],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    path = directory / "disk.raw"
    with path.open("xb") as disk, fs.open("rb") as data:
        disk.truncate(DISK)
        write_gpt(disk, case)
        disk.seek(START)
        shutil.copyfileobj(data, disk)
        if case == "raw":
            disk.seek(START + 1024)
            disk.write(bytes(1024))
        if case == "dirty":
            disk.seek(START + 1024 + 58)
            disk.write(b"\x00\x00")
    return path


def check_inputs():
    for line, uuid in [(MAP, SD_UUID), (MAP, PART), ("", FS), (MAP, "bad"),
                       (MAP.replace(str(LENGTH//512), "2"), FS),
                       (MAP.replace(str(DISK//512), str(START//512)), FS)]:
        try:
            root_map(line, uuid)
        except ValueError:
            continue
        raise ValueError("принят ошибочный манифест")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("kernel", type=Path, help="ARM64 Image с PCI UFS")
    parser.add_argument("out", type=Path, help="новый каталог журналов")
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--root-check", action="store_true", help="проверить сценарий корня A")
    args = parser.parse_args()
    args.out.mkdir(mode=0o700)
    check_inputs()
    inv = args.inventory.read_bytes()
    reference = args.reference.read_bytes()
    check(sha256(reference).hexdigest() == DONOR, "образ B изменён")
    kernel, ram, _ = boot.unpack(inv)
    files = contents(ram)
    module = files["miel-ufs-clocks.ko"][1]
    check("root-map" not in files and inv == build(reference, module), "инвентаризация")
    root = build(reference, module, root_map(MAP, FS))
    root_kernel, root_ram, root_dt = boot.unpack(root)
    check(root_kernel == kernel and root_dt == boot.unpack(inv)[2], "ядро и DTB")
    root_files = contents(root_ram)
    check({k: v for k, v in root_files.items() if k != "root-map"} == files,
          "различия между A и диагностикой")
    (args.out / "Image").write_bytes(gzip.decompress(kernel))
    if args.root_check:
        root_files["check"] = (0o100644, (HERE / "root-check.sh").read_bytes())
        # Проверяем управление первым запуском. Хеширование проверено отдельно
        # на реальном UFS и в тесте переноса.
        root_files["move-io"] = (0o100755, b"""#!/bin/busybox sh
[ "$1" = verify ] || exit 1
grep -q miel.verify-fail /proc/cmdline && exit 1
exit 0
""")
    # Подмена только поставщика платформы в оперативном initramfs виртуальной платы.
    # Архив физического устройства не содержит обхода аппаратных проверок.
    for name, items in [("root", root_files), ("inventory", files)]:
        (args.out / name).write_bytes(archive({**items, "platform": (0o100644, PLATFORM)}))
    cases = {
        "ok": "MIEL-UFS-TEST-PID1-OK", "inventory": "STOP inventory",
        "lun2": "MIEL-UFS-TEST-PID1-OK", "raw": "REJECT ext4",
        "b": "STOP slot", "conflict": "STOP slot", "no-slot": "STOP slot",
        "number": "REJECT number", "label": "REJECT missing", "siblings": "REJECT siblings",
        "wrong-gpt": "REJECT layout", "size": "REJECT layout", "uuid": "REJECT ext4",
        "dirty": "REJECT dirty", "marker": "REJECT marker", "init": "REJECT init",
        "fstab": "REJECT fstab", "double": "REJECT ambiguous", "virtio": "REJECT timeout",
    }

    if args.root_check:
        # Без таблицы хешей в стенде первый запуск обязан остановиться.
        cases["marker"] = "MIEL-UFS-TEST-PID1-OK"
        cases["firstbad"] = "REJECT verify"
        cases["journal"] = "MIEL-UFS-TEST-PID1-OK"
        cases["journal-unmarked"] = "REJECT recovery"

    def run(case):
        expected = cases[case]
        suffix = {"b": "androidboot.slot_suffix=_b", "no-slot": "",
                  "conflict": "androidboot.slot_suffix=_a androidboot.slot=b"}.get(
                      case, "androidboot.slot_suffix=_a androidboot.slot=a")
        if case == "firstbad":
            suffix += " miel.verify-fail"
        archive_name = "inventory" if case == "inventory" else "root"
        command = [os.environ.get("QEMU", "qemu-system-aarch64"), "-machine", "virt",
                   "-cpu", "cortex-a76", "-m", "768", "-nic", "none", "-nographic",
                   "-no-reboot", "-kernel", args.kernel, "-initrd", args.out / archive_name,
                   "-append", "console=ttyAMA0 rdinit=/init panic=-1 " + suffix]
        with tempfile.TemporaryDirectory(dir=args.out) as tmp:
            path = fixture(Path(tmp), files["bin/busybox"][1], case)
            if case != "virtio":
                command += ["-device", "ufs,id=ufs0,serial=FLEURTEST"]
            drives = [path]
            if case == "double":
                second = Path(tmp) / "second"
                second.mkdir()
                drives.append(fixture(second, files["bin/busybox"][1], case))
            if case == "lun2":
                # На телефоне userdata виден на третьем диске UFS.
                empty = [Path(tmp) / ("empty%d.raw" % i) for i in range(2)]
                for item in empty:
                    with item.open("xb") as small:
                        small.truncate(8 * MIB)
                drives = [*empty, path]
            for lun, drive in enumerate(drives):
                device = (f"ufs-lu,drive=d{lun},lun={lun}" if case != "virtio" else
                          "virtio-blk-device,drive=d0,logical_block_size=4096,physical_block_size=4096")
                command += ["-drive", f"if=none,format=raw,snapshot=off,id=d{lun},file={drive}",
                            "-device", device]
            log = args.out / (case + ".log")
            with log.open("wb") as stream:
                result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                        timeout=55)
        data = log.read_text(errors="replace")
        success = case in ("ok", "lun2") or (args.root_check and case in ("marker", "journal"))
        check(result.returncode == 0 and expected in data and "Kernel panic" not in data
              and ("MIEL-UFS SWITCH" in data) == success
              and (not (success or case == "inventory") or MAP in data)
              and (case != "inventory" or "EXT4-fs (" not in data)
              and (success or (" r/w " not in data and " read-write " not in data)),
              case + "\n" + data[-900:])
        print(case, expected, flush=True)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(run, args.cases or cases))


if __name__ == "__main__":
    main()
