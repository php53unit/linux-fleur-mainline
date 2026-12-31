"""Путь от HAL к отключению Linux IRQ в начальной таблице soc2_1x1."""
import re
from stock170 import check, relocs, wifi

check(wifi, "halDisableInterrupt",
      "@f9400008 @aa0003f3 @f9400108 @f9408508 @b4000068 @aa1303e0 "
      "@d63f0100 @528ecd08 @72a00048 @38286a7f")
check(wifi, "asicDisableInterrupt",
      "@528f9c08 @72a00048 @f8686808 @b946e900 disable_irq_nosync")
if not re.search(r"^0000000000009028\s+R_AARCH64_ABS64\s+asicDisableInterrupt$", relocs, re.M):
    raise SystemExit("V194_CALLBACK")
print("V194_DISABLE bus_offset=264 irq_offset=1768 flag_offset=0x27668")
