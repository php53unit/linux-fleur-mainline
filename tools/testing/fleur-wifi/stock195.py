"""Проверка счётчика отключений и выбора маскирования в ядре v129."""
import struct
from stock185 import base
from stock187 import check, relative
from stock129 import kernel

relative(0x1b4c418, 0x1654ca0, 0xbf70c)
relative(0x1b4c430, 0x1654ca8, 0x1688bb4)
if not kernel.startswith(b"disable_irq_nosync\0", 0x1688bb4):
    raise SystemExit("V195_NAME")

# Вызов 0xc28ec только при переходе глубины с нуля на единицу.
check(0xbf73c, 0xb9408008, 0xaa0003f3, 0x11000509, 0xb9008009,
      0x35000068, 0xaa1303e0, 0x94000c66)
check(0xc28f8, 0xf9401c0a, 0xb9407809, 0xaa0003f3, 0x9100a000,
      0xb9400148, 0x37800108, 0x32100108, 0xb9000148,
      0xf9402268, 0xf940150a, 0xb400020a)
check(0xc2960, 0x369fffa9, 0xf9401e69, 0x39400929, 0x360ffe69, 0x17fffff9)
check(0xc2938, 0xf9401d08, 0xb40000c8, 0xd63f0100)

# В обеих таблицах между именем и маской нет релокации для +40.
for entry, chip, mask in ((0x1c1ec58, 0x1d479d8, 0x46c53c),
                          (0x1c1ed18, 0x1d47ae8, 0x46cc14)):
    check(chip + 40, 0, 0)
    if struct.pack("<QQ", base + chip + 40, 1027) in kernel:
        raise SystemExit("V195_RELA")
    relative(entry + 24, chip + 56, mask)
print("V195_DISABLE depth=128 disabled_bit=16 unlazy_bit=19 mask_offset=56")
