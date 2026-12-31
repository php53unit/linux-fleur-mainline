"""Назначение таблицы GICv3 и обработчика SPI в штатном ядре fleur."""
from stock185 import check, kernel, relative

for entry, pair, fn, label, name in (
        (0x1b5fd98, 0x165b520, 0xc6080, 0x16891c7, b"irq_domain_set_info"),
        (0x1b9b2e8, 0x166f190, 0xc2fd4, 0x1688d95, b"handle_fasteoi_irq")):
    relative(entry, pair, fn)
    relative(entry + 24, pair + 8, label)
    if not kernel.startswith(name + b"\0", label):
        raise SystemExit("V186_EXPORT")

# Начальное слово не гарантирует сохранение значения при запуске.
check(0x1d479d0, 1)
check(0x46c27c, 0xf000c6c8, 0xb949d108, 0xf000c6c9, 0x8b3bc399,
      0x912ba129, 0x7100011f, 0xf000c6c8, 0x91276108, 0x9a88c138)
# Для INTID 317 проверяются обе верхние границы до выбора пути SPI.
check(0x46c2a0, 0xf100433f, 0x54000a03, 0xd000c388, 0xb94d6d08,
      0xd34dff29, 0xb5000069, 0xeb08033f, 0x54000942,
      0xb94d42c9, 0x9ac922e9, 0xeb09033f, 0x540008c2,
      0xf1007f3f, 0x0b1b029a, 0x54fffaa9, 0xeb08033f, 0x540002a2)
# X2 = INTID, X3 = выбранный X24, X5 = handle_fasteoi_irq.
check(0x46c2e4, 0xf94012a4, 0xd0ffe2a5, 0xaa1503e0, 0x2a1a03e1,
      0xaa1903e2, 0xaa1803e3, 0x913f50a5, 0xaa1f03e6, 0xaa1f03e7,
      0x97f1675e)
print("V186_SELECT initial=1 gt=0x1d47ae8 le=0x1d479d8")
print("V186_SPI irq_domain_set_info chip=x24 handler=handle_fasteoi_irq")
