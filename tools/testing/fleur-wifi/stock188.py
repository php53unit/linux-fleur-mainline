"""Две реализации завершения GICv3 в ядре Xiaomi из v129."""
from stock187 import check

# Первая таблица пишет младшие 32 бита INTID в EOIR1.
check(0x46c614, 0xb9400808, 0xd518cc28, 0xd5033fdf, 0xd65f03c0)
# Во второй UBFX проверяет биты 13..31, TBNZ проверяет бит 20 состояния.
check(0x46ccf4, 0xf9400408, 0xd34d7d09, 0x350000e9, 0xf9400809,
      0x39400929, 0x37200089, 0x92407d08, 0xd518cb28, 0xd5033fdf, 0xd65f03c0)
print("V188_EOI first=ICC_EOIR1_EL1 second=ICC_DIR_EL1 limit=8192 skip_bit=20")
