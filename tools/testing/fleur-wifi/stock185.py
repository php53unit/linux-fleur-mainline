"""Проверка статических таблиц GICv3 и ветвей irq_set_irq_wake в Image v129."""
import struct

from stock155 import check, kernel

base = 0xffffff8008080000


def relative(offset, target, value):
    # В Image указатели ещё нулевые. Адрес назначения и значение берём из RELA.
    if struct.unpack_from("<QQQ", kernel, offset) != (base + target, 1027, base + value):
        raise SystemExit(f"V185_RELA {offset:#x}")


if not (kernel.startswith(b"GICv3\0", 0x14f1277) and
        kernel.startswith(b"irq_set_irq_wake\0", 0x1688bee)):
    raise SystemExit("V185_NAMES")

# Пара value/name экспортированного символа.
relative(0x1b5fe88, 0x165b570, 0xbfa74)
relative(0x1b5fea0, 0x165b578, 0x1688bee)
for entry, chip in ((0x1c1ec58, 0x1d479d8), (0x1c1ed18, 0x1d47ae8)):
    relative(entry, chip + 8, 0x14f1277)
    check(chip + 264, 0x15, 0)
    print(f"V185_GIC chip={chip:#x} flags=0x15")

# LDRB +264 и TBNZ #4 ведут прямо к изменению бита 14 без BLR.
check(0xbfad0, 0xf9402008, 0x39442109, 0x37200429, 0xf9403908)
check(0xbfaec, 0xd63f0100)
check(0xbfb20, 0xf9402008, 0x39442109, 0x37200109, 0xf9403908)
check(0xbfb3c, 0xd63f0100)
check(0xbfb48, 0xf9401e68, 0x2a1f03f4, 0xb9400109, 0x12117929, 0x14000005)
check(0xbfb5c, 0xf9401e68, 0x2a1f03f4, 0xb9400109, 0x32120129, 0xb9000109)
print("V185_WAKE skip_bit=4 callback_offset=112 state_bit=14")
