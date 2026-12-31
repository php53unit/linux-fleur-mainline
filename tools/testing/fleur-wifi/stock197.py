"""Запись флага HAL после callback включения IRQ для soc2_1x1."""
import re
from stock194 import check, relocs, wifi

check(wifi, "halEnableInterrupt",
      "@f9400008 @aa0003f3 @f9400108 @f9408108 @b4000068 @aa1303e0 "
      "@d63f0100 @528ecd08 @72a00048 @52800029 @38286a69")
check(wifi, "asicEnableInterrupt",
      "@528f9c08 @72a00048 @f8686808 @b946e900 enable_irq")
if not re.search(r"^0000000000009020\s+R_AARCH64_ABS64\s+asicEnableInterrupt$", relocs, re.M):
    raise SystemExit("V197_CALLBACK")
print("V197_ENABLE bus_offset=256 irq_offset=1768 flag_offset=0x27668 store_after_call=1")
