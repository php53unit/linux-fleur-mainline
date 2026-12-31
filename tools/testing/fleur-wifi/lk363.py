"""Проверка альтернативных ссылок на загрузчик и таблицу LK."""
from struct import pack, unpack_from
from lk357 import calls, check, lk, ptr, require, table, u32

got = 0x2a87e + u32(0x2b21c)
check(0x2abf2, "dff830172246dff82c07234679587844fff719f8")
require(lk.startswith(b"continue\0", 0x2ac04 + u32(0x2b328)), "continue")
require(ptr(got + u32(0x2b324)) == 0x2bf2d, "continue handler")
check(0x2bf2c, "154a002108b5154b7a44126810687b441b68196080b912487844fef77ffa2af0e1fa104878440068f9f700ff31f05efbbde80840fcf77cbf")
check(0x2bf64, "fff7a8ff0a487844fef7acf809487844fef768fa41f2883031f094f8e3e7")
require(u32(0x2bf3e + u32(0x2bf88)) == u32(got + u32(0x297f0)), "mode")

# Дополняем BL из v357 безусловными Thumb B.W, включая хвостовые переходы.
targets = {0x5068c, 0x50794, 0x50818, 0x50868, 0x64478, 0x6478c, 0x2c654, 0x28e5c}
branches = {}
for pc in range(512, 0x99000, 2):
    hi, lo = unpack_from("<HH", lk, pc)
    if hi & 0xf800 != 0xf000 or lo & 0xd000 != 0x9000:
        continue
    sign = (hi >> 10) & 1
    i1 = 1 ^ sign ^ ((lo >> 13) & 1)
    i2 = 1 ^ sign ^ ((lo >> 11) & 1)
    offset = -(sign << 24) + (i1 << 23) + (i2 << 22) + ((hi & 1023) << 12) + ((lo & 2047) << 1)
    dest = pc + 4 + offset
    if dest in targets:
        branches[pc] = dest
require(branches == {0x2bf60: 0x28e5c, 0x50892: 0x50818}, "tail branches")
require([p for p, t in calls.items() if t == 0x5068c] == [0x5079a, 0x5081c, 0x5086a], "lookup")
# Отсутствие литералов не исключает вычисление адресов во время работы.
for pos in (table, table + 12, 0x5068d, 0x50795, 0x64479, 0x6478d):
    require(pack("<I", u32(0x274) + pos - 512) not in lk, hex(pos))
print("V363_LK continue=normal_path mode=0 alternative_binding=unproven")
