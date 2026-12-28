#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Метки Miel №17. Выводятся только проверенные поля, без текстов дампа."""
import argparse
import binascii
import fcntl
import os
from pathlib import Path
import re
import stat
import struct
import sys

# Индексы и смещения из drivers/soc/mediatek/miel-rr.h.
STEPS = ("seed deep core processors platform devices late noirq disable disabled "
         "syscore syscore_done psci_call psci_reject psci_return syscore_resume "
         "syscore_resumed enable enabled resume_noirq resume_early resumed end").split()
FRAME = struct.Struct("<4sIII")
EXP_SIZE = 40 * 1024 * 1024


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def decode(v, complement, tag):
    check(v ^ complement == 0xffffffff, "разрыв контрольной пары")
    check(v >> 16 == tag and tag != 0, "чужой идентификатор загрузки")
    check(v & 0xc000 == 0xc000, "сигнатура")
    index = (v >> 8) & 31
    check(index < len(STEPS), "неизвестный этап")
    rc = v & 0xff
    return STEPS[index], int(bool(v & 0x2000)), rc - 256 if rc >= 128 else rc


def serial(data, tag):
    check(0 < len(data) <= 4 * FRAME.size, "размер записи UART")
    out = []
    for off in range(0, len(data), FRAME.size):
        check(len(data) - off >= FRAME.size, "оборванный кадр")
        magic, v, inv, crc = FRAME.unpack_from(data, off)
        check(magic == b"PMR1" and crc == binascii.crc32(data[off:off+12]), "кадр UART")
        step, deep, rc = decode(v, inv, tag)
        check(deep, "получен pm_test")
        out.append((step, rc))
    return out


def read_expdb(read_at, tag):
    # Только фактическая разметка Miel. Адрес из непроверенного заголовка не используем.
    def exact(offset, size):
        data = read_at(offset, size)
        check(len(data) == size, "короткое чтение")
        return data

    h = exact(0, 4144)
    check(struct.unpack_from("<III", h) == (0xaee0dead, 17, 4144), "версия IPANIC")
    check(struct.unpack_from("<II", h, 20) == (4096, 38797312), "геометрия IPANIC")
    for off, name, start, size in ((48, b"SYS_RAMCONSOLE_RAW", 8192, 2048),
                                   (112, b"SYS_PSTORE_RAW", 10240, 917504)):
        check(h[off+32:off+64].split(b"\0")[0] == name, "имя секции")
        check(struct.unpack_from("<6I", h, off) == (0, 1, start, size, size, 0),
              "флаги или границы секции")

    rr = exact(8192, 2048)
    head = struct.unpack_from("<16I", rr)
    check(head[:7] == (0x43474244, 64, 128, 16, 192, 256, 64)
          and head[10:13] == (2048, 320, 0) and not head[15], "разметка ram_console")
    v, = struct.unpack_from("<I", rr, 700)
    inv, = struct.unpack_from("<I", rr, 804)
    result = decode(v, inv, tag) if v or inv else None
    # Текст ramoops у №17 без тега. Совпадения не доказывают связь с этим запуском.
    pstore = exact(10240, 917504)
    count = len(re.findall(rb"PM25 psci_(?:call|return|reject) -1 (?:0|-[1-9][0-9]{0,2})\n",
                           pstore))
    check(rr == exact(8192, 2048) and h == exact(0, 4144), "копия меняется")
    return result, count


def phone(tag):
    p = Path("/sys/class/block/sdc4")
    check(os.uname().machine == "aarch64" and os.uname().nodename == "miel"
          and "androidboot.slot_suffix=_a" in Path("/proc/cmdline").read_text().split(),
          "ожидалась Miel на A")
    check("PARTNAME=expdb" in (p / "uevent").read_text().splitlines()
          and (p / "dev").read_text().strip() == "8:36"
          and int((p / "start").read_text()) == 6208
          and int((p / "size").read_text()) * 512 == EXP_SIZE
          and not any((p / "holders").iterdir()), "раздел expdb не подтверждён")
    check(not any(line.split()[2] == "8:36"
                  for line in Path("/proc/self/mountinfo").read_text().splitlines()), "смонтирован")
    fd = os.open("/dev/sdc4", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        check(stat.S_ISBLK(st.st_mode) and st.st_rdev == os.makedev(8, 36), "устройство")
        check(fcntl.ioctl(fd, 0x80081272, bytes(8)) == struct.pack("<Q", EXP_SIZE),
              "BLKGETSIZE64")
        return read_expdb(lambda pos, n: os.pread(fd, n, pos), tag)
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="source", required=True)
    uart = sub.add_parser("serial")
    uart.add_argument("path", type=Path)
    uart.add_argument("tag", type=lambda s: int(s, 16))
    uart.add_argument("scenario", choices=["reset", "resume_reset", "reject", "return"])
    sub.add_parser("expdb").add_argument("tag", type=lambda s: int(s, 16))
    args = parser.parse_args()
    check(0 < args.tag <= 0xffff, "тег")
    if args.source == "expdb":
        record, count = phone(args.tag)
        print("PM25_UNTAGGED_PSCI_COUNT", count)
        if not record:
            print("PM25_EMPTY")
            return 2
        print("PM25_RR step=%s deep=%d rc=%d" % record)
    else:
        with args.path.open("rb") as f:
            records = serial(f.read(4 * FRAME.size + 1), args.tag)
        wanted = [("psci_call", 0)]
        if args.scenario == "reject":
            wanted += [("psci_reject", -1), ("psci_return", -95), ("end", -95)]
        if args.scenario in ("resume_reset", "return"):
            wanted.append(("psci_return", 0))
        if args.scenario == "return":
            wanted.append(("end", 0))
        check(records == wanted, "неожиданная последовательность")
        print("PM25_UART_OK", args.scenario, records)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit("PM25_INVALID " + str(exc))
