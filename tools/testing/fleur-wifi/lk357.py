"""Проверка полей таблицы LK и связей между вызовами в локальном образе."""
from pathlib import Path
from struct import unpack_from
import sys

from lk355 import inspect_lk, require

lk = Path(sys.argv[1]).read_bytes()
inspect_lk(lk)


def u32(offset):
    return unpack_from("<I", lk, offset)[0]


def ptr(offset):
    return u32(offset) - u32(0x274) + 512


def check(pc, code):
    require(lk.startswith(bytes.fromhex(code), pc), hex(pc))


# Поиск имён в двух записях по 28 байт. Поле +12 заполняется в RAM.
check(0x50692, "dff840800027f8447e01a6eb8706")
table = 0x5069c + u32(0x506d4)
require(table == 0x1723f0, "table")
for field, name in ((0, b"boot"), (4, b"recovery"), (28, b"vendor_boot")):
    require(lk.startswith(name + b"\0", ptr(table + field)), "name")
for row in (table, table + 28):
    require(u32(row + 12) == u32(row + 16) == 0, "initial buffer")
check(0x507b4, "29466369304698470546e060")
check(0x50824, "c06830b1a369216998470023e360")
check(0x50868, "08b5fff70fff00b1c06808bd")
check(0x644bc, "e3684fea0a17da19d8599168ecf764f90546")
check(0x644dc, "7968ba68daf714ec23699a45e8d32846ebf764fa")
check(0x4f9d0, "0446284600f048ff0646284600f044ff002c00f06581")
check(0x4fcb0, "d3f75cfe0028c2d059487844eef7c8f8bde7")
require(lk.startswith(b"boot image is NULL", 0x4fcbe + u32(0x4fe20)), "null")
require(lk.startswith(b"boot image decapsulate fail!", 0x4fc46 + u32(0x4fe14)), "fail")
# Ветка версии 2 ведёт к вычислению адреса DT из базы boot.
require(0x4face + 2 * lk[0x4fad0] == 0x4fb70, "v2")
check(0x4fb7c, "106b576a156c116d936cd66d0028")
check(0x4fb8e, "e8182e446b42013e01381e40294418402f443044013928441940013f01443b401944")
check(0x50b5a, "9df80c209df80e30174902f00f0203f00f039a427944acbf0023012351f8230008b010bd")
slots = 0x50b72 + u32(0x50bc0)
for i, suffix in enumerate((b"_a", b"_b")):
    require(lk.startswith(suffix + b"\0", ptr(slots + 4 * i)), "suffix")
check(0x644fc, "ecf714fb039000285fd0")
check(0x6454e, "664a7a44daf7dbfa00283cdd3046c8f7f8fd")
print("V357_LK records=2 initial=null v2=boot suffix=priority fastboot_binding=unknown")


def direct_calls(start, end):
    # Только прямые Thumb BL. Косвенные вызовы и переходы здесь не учитываются.
    for pc in range(start, end, 2):
        hi, lo = unpack_from("<HH", lk, pc)
        if hi & 0xf800 != 0xf000 or lo & 0xd000 != 0xd000:
            continue
        sign = (hi >> 10) & 1
        i1 = 1 ^ sign ^ ((lo >> 13) & 1)
        i2 = 1 ^ sign ^ ((lo >> 11) & 1)
        delta = -(sign << 24) + (i1 << 23) + (i2 << 22) + ((hi & 1023) << 12) + ((lo & 2047) << 1)
        yield pc, pc + 4 + delta


calls = dict(direct_calls(0x200, 0x99000))
for dest, expected in ((0x50794, [0x644c8]), (0x64478, [0x64966]),
                       (0x4f9b8, [0x2c67e, 0x644ec]), (0x50874, [0x28246])):
    require([pc for pc, target in calls.items() if target == dest] == expected, hex(dest))
print("V357_CALLS cmd_boot=parser named_writer=other_path")
