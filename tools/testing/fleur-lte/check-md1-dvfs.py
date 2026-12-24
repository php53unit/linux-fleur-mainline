#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверить привязку разбора DVFS к локальному md1img P89, без доступа к PMIC."""
import argparse
import hashlib
from pathlib import Path
import struct


def require(condition, name):
    if not condition:
        raise ValueError(name)


def check(image):
    # В этом пакете длина md1rom включает CHECK_HEADER, смещения кода
    # отсчитываются от начала содержимого секции после заголовка MTK.
    require(len(image) >= 512, "короткий заголовок MTK")
    magic, length, name = struct.unpack_from("<II32s", image)
    require(magic == 0x58881688 and name.rstrip(b"\0") == b"md1rom", "секция md1rom")
    require(struct.unpack_from("<I", image, 52)[0] == 512, "длина заголовка MTK")
    require(length == 0x1466a90 and len(image) >= length + 512, "размер md1rom")
    header = image[length:length + 512]
    require(header[:12] == b"CHECK_HEADER" and header[24:34] == b"MT6781_S00"
            and header[104:130] == b"MOLY.LR13.R2.MP.V16.1.P89\0", "версия P89")
    rom = memoryview(image)[512:length]
    require(hashlib.sha256(rom[0x375c04:0x3799d0]).hexdigest() ==
            "96f8b38be78dabfc026788c1d070cf30c2e217490af6892ecfd3bf0617f89c4a",
            "несовпадение исследованного участка MIPS16")
    require(struct.unpack_from("<4I", rom, 0x376768) ==
            (0x23030f1c, 0x23030efc, 0x23030784, 0x23030744), "адреса таблиц BUCK")
    require(struct.unpack_from("<2I", rom, 0x37929c) ==
            (0x23030efc, 0x23030f1c), "адреса выходов PTP")
    sram = (0x3e,) + (0x4f,) * 7
    vm = (0x1c, 0x24, 0x2c, 0x34) + (0x3c,) * 4
    for pos, reg, codes in ((0x13bda14, 0x1bf2, sram), (0x13bda34, 0x1bf8, sram),
                            (0x13bda54, 0x15a6, vm)):
        require(struct.unpack_from("<8I", rom, pos) ==
                tuple(reg << 16 | code for code in codes), f"таблица {reg:#06x}")


def first_sram(adjusted_vm2):
    # Участок 0x90379148..0x9037915a использует скорректированный
    # третий элемент, а не наблюдаемый первый селектор VMODEM.
    value = (adjusted_vm2 + 80) * 10800 + 75200
    rounded = (value + 9999) // 10000 * 10000
    return 56 if rounded < 1360000 else rounded // 10000 - 80


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    try:
        check(args.image.read_bytes())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("P89 MT6781. Участок DVFS/PTP, адреса и три таблицы совпадают.")
    print("Пример вычисления, без подтверждения фактического VMODEM[2]")
    for sample in (0x28, 0x2c):
        print(f"VMODEM[2]={sample:#04x} VSRAM[0]={first_sram(sample):#04x}")
