"""Очистка бита немедленного маскирования при снятии последнего обработчика."""
from stock195 import check, kernel, relative

relative(0x1b57398, 0x1658720, 0xc0a40)
relative(0x1b573b0, 0x1658728, 0x1688c33)
if not kernel.startswith(b"free_irq\0", 0x1688c33):
    raise SystemExit("V196_NAME")
check(0xc0a7c, 0x97ffff42)
# После удаления элемента пустая голова списка ведёт к AND с ~BIT(19).
check(0xc0818, 0xf9000109, 0x94001d87, 0xf9403a68, 0xb40002a8,
      0xf9405e79, 0xb5000359, 0x1400001c)
check(0xc0878, 0xb9407a68, 0xaa1303e0, 0x120c7908, 0xb9007a68, 0x940007d0)
print("V196_FREE action_offset=112 status_offset=120 last_clear=0x80000")
