import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
# Порядок блоков в ELF отличается от порядка выполнения wlanIST.
check(wifi, "wlanIST", "nicpmSetDriverOwn @34000168 @36000074 nicEnableInterrupt "
      "nicpmSetFWOwn nicProcessIST @34000260 @b4fffb40 @3607fb08")
check(wifi, "nicEnableInterrupt", "halEnableInterrupt")
check(wifi, "halEnableInterrupt", "@f9408108 @b4000068 @d63f0100 @52800029 @38286a69")
check(wifi, "asicEnableInterrupt", "enable_irq")
check(wifi, "asicDisableInterrupt", "disable_irq_nosync")
check(wifi, "asicPdmaConfig", "@52800061 @2a1503e2 asicPdmaIntMaskConfig")
check(wifi, "asicPdmaIntMaskConfig",
      "@52884081 kalDevRegRead @7100049f @54000321 @36000088 @32030129 "
      "@360803c8 @531c3d08 @12082d49 @32000508 @36000088 @12027929 "
      "@360800c8 @52800189 @72bfe009 @0a090108 kalDevRegWrite")
