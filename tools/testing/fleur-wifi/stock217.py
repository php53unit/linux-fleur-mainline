"""Проверка выхода D3 до чтения статуса и общего пути включения IRQ."""
from stock145 import check, wifi

check(wifi, "nicProcessISTWithSpecifiedCount",
      "@528ecc88 @72a00048 @b8686808 @71000d1f @540002e1 "
      "@52800234 @72b80034 @36080888 kalPrintLog @14000036 "
      "@2a0103f4 @34000681 kalDevReadIntStatus @2a1403e0")
check(wifi, "wlanIST",
      "@36000074 nicEnableInterrupt nicpmSetFWOwn nicProcessIST "
      "@34000260 @362801a8 kalPrintLog @b4fffb40 @3607fb08 "
      "__pm_relax @17ffffd6")
print("V217_D3 offset=0x27664 state=3 status=0xc0010011 reads=0 irq_request=fgEnInt")
