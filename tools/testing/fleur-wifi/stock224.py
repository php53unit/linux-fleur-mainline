"""Начальные значения OID и выбор статуса после ожидания."""
from stock222 import check, wifi

check(wifi, "kalIoctlByBssIdx",
      "@528f6209 @72a000c9 @8b090014 @32020be9 @b902f2c9 @b900ce89 "
      "@b90216df @b8460f48 @34000b28 set_bit @5283a981 @aa1a03e0 "
      "wait_for_completion_timeout @aa0003f9 @340000f9 @b942f2d6 "
      "@71040edf @540002c1 @b940cd16 @14000013 @32020bf6 clear_bit")
check(wifi, "kalOidComplete",
      "@528f6208 @72a000c8 @8b080013 @2a0303fa wlanoidClearTimeoutCheck "
      "@b900ce7a completion_done complete")
check(wifi, "main_thread", "@71040c1f @b902f2e0 @540000a1 wlanoidTimeoutCheck")
print("V224_OID initial=0xc0000001 status=752 pending=0x103 reply=0x67bdc ticks=7500")
