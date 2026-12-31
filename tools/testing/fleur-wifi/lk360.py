"""Сверка callback boot и входа парсера LK после проверок v357–359."""
from lk357 import check, ptr, require, table, u32

require(ptr(table + 20) == 0x506d9, "boot Thumb callback")
require(ptr(table + 28 + 20) == 0x50731, "vendor_boot Thumb callback")
# При размере <= 128 МиБ хвостовой переход ведёт к общей функции адреса.
check(0x506d8, "b0f1006f01d8b3f705bd00207047")
check(0x40ec, "4ff09c407047")
# Аргументы callback — размер и имя. Сохраняются результат и размер.
check(0x50794, "70b50e460546fff777ff0446e8b1c36833b1d3f7e1f860b9a369e06821699847")
check(0x507b4, "29466369304698470546e06038b1266170bd")
check(0x507d2, "2061")
check(0x2c654, "2de9f04f40f27c609db00f46914612f079fa002800f07881")
check(0x2c66c, "394640f27c620446c94d12f04aeb3846002623f09bf9")
# До первого поиска входной r0 замещается строкой boot.
check(0x4f9b8, "f0b5adf2a46ddff824547746dff820047d44784400f04cff")
require(0x4f9ce + u32(0x4fde8) == ptr(table), "boot literal")
require(0x4f9cc + u32(0x4fde4) == ptr(table + 28), "vendor_boot literal")
check(0x4f9e6, "05462046fff753fe")
print("V360_LK boot_callback=0x506d8 base=0x4e000000 parser=named runtime=unknown")
