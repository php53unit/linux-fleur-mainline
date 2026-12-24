"""Проверка таблицы и ветвей LastBus в том же Image, что и v155."""
from stock155 import check
from stock129 import config

if "CONFIG_MTK_LASTBUS_INTERFACE=y" not in config:
    raise SystemExit("V160_CONFIG")

# Инициализатор передаёт адрес таблицы. Поля считываются по +8, +196 и +208.
check(0x1711e64, 0xd0003420, 0x9132a000, 0x97bf3740)
table = 0x1d97ca8
check(table + 8, 15)
check(table + 188, 0x504, 0x508, 0xd04)
check(table + 208, 0xd08)
check(0x6dfe18, 0xb940c408)
check(0x6dfe54, 0x37000116)
check(0x6dfec4, 0xb940d289)
check(0x6dff04, 0x1100135a)
check(0x6dff10, 0xb9400a89, 0x51000529, 0x6b0902df, 0x54fffd49)
print("V160_INFRA ctrl=0xd04 snapshot=0xd08 count=15 stride=4")

# Общий путь объединяет младшие биты INFRA и PERI до чтения снимка.
check(0x6e02a4, 0xb940c508, 0x8b080128, 0xb940010a)
check(0x6e02c4, 0x12000154)
check(0x6e02d0, 0xb940bd29, 0x8b090108, 0xb9400108)
check(0x6e02ec, 0x12000108, 0x2a140114, 0x35000274)
check(0x6e039c, 0xb940d108)
check(0x6e03cc, 0x11001318, 0xb9400909)
print("V160_COMBINED infra_bit0_OR_peri_bit0")
