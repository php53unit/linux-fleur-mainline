"""Короткий путь wlanIST к включению IRQ в модуле Xiaomi."""
from stock197 import check, wifi

check(wifi, "wlanIST",
      "@2a0103f4 @aa0003f3 nicpmSetDriverOwn @528ecd48 @72a00048 @38686a68 "
      "@34000168 @36000074 @aa1303e0 nicEnableInterrupt @aa1303e0 @2a1f03e1 "
      "nicpmSetFWOwn")
check(wifi, "nicEnableInterrupt",
      "@a9bf7bfd @910003fd halEnableInterrupt @a8c17bfd @d65f03c0")
print("V198_IST short_path_byte=0x2766a enable_arg_bit=0 enable_before_fwown=1")
