"""Размещение GLUE_INFO в модуле Xiaomi и повторная инициализация."""
from stock205 import check, wifi

check(wifi, "init_module",
      "@52800101 @aa1f03e2 wiphy_new_nm @b4001580 @aa0003f5 "
      "@52900c00 @72a000c0 vmalloc @b40016a0 @52900c02 @72a000c2 "
      "@2a1f03e1 @aa0003f6 memset @f90232b6")
check(wifi, "wlanNetCreate",
      "@f9423115 @52900c02 @72a000c2 @2a1f03e1 @aa1503e0 memset "
      "@aa1503e0 wlanAdapterCreate")
check(wifi, "wlanRemove", "wlanOffStopWlanThreads glBusFreeIrq wlanNetDestroy")
check(wifi, "wlanNetDestroy",
      "@f9423113 kalCancelTimer glClearHifInfo @528f6214 @72a000d4 "
      "@f8746a60 wlanAdapterDestroy @f8346a7f")
check(wifi, "cleanup_module", "wlanGetWiphy @b4000e60 @f9423000 kvfree wiphy_free")
# Изучаем только прямые вызовы, не делая выводов о вложенных функциях.
for name in ("wlanRemove", "wlanNetDestroy"):
    body = wifi.split("<" + name + ">:\n", 1)[1].split("\n\n", 1)[0]
    if any(symbol in body for symbol in ("<kvfree>", "<vfree>", "<wiphy_free>")):
        raise SystemExit("V206_FREE " + name)
print("V206_GLUE wiphy_offset=1120 private=8 vmalloc=0x68060 create_memset=0x68060")
