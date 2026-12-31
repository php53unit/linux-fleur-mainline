"""Запись fgIsPowerOff до подтверждения остановки WLAN."""
from stock176 import check, wifi

# STRH записывает сразу два соседних поля. Последующие STRB меняют только первое.
check(wifi, "glSetHifInfo", "@528f3c88 @72a000c8 @5280002a @8b080008 @7900010a")
check(wifi, "halHifSwInfoInit", "@528f9c08 @72a00048 @8b080015 @f94002b7 "
      "halWpdmaAllocRing @528f251b @72a000db halWpdmaInitTxRing halWpdmaInitRxRing "
      "@8b1b02f9 @3902f33f")
check(wifi, "halHifPowerOffWifi", "@528f9c08 @72a00048 @8b080018 @f9400308 "
      "@528f2509 @72a000c9 @8b090119 nicpmSetDriverOwn nicProcessISTWithSpecifiedCount "
      "@52800036 wlanSendNicPowerCtrlCmd @2a1f03e1 @3902f336 nicpmSetFWOwn "
      "@2a1f03e1 wlanCheckWifiFunc nicDisableInterrupt")
check(wifi, "nicpmSetFWOwn", "halSetFWOwn")
check(wifi, "halSetFWOwn", "@528f9c09 @72a00049 @8b090017 @f94002e8 "
      "@528f3c89 @72a000c9 @8b090116 @394002c8 @350000e8 nicProcessIST")
print("V177_OFF glue=0x679e4 base=0x67928 displacement=188 setup=1 init=0 shutdown=1")
