"""Сопоставление объекта OID при остановке, ответе и ожидании."""
from stock205 import check, wifi

check(wifi, "kalOidComplete",
      "@aa0003f7 wlanoidClearTimeoutCheck @528f6e0a @72a000ca "
      "@8b0a02f6 @aa1603e0 completion_done @360009a0 @aa1603e0 complete")
# Адрес GLUE_INFO + 0x67b10 + 96 сохраняется на стеке по sp + 24.
check(wifi, "kalIoctlByBssIdx",
      "@528f6209 @72a000c9 @8b090014 @aa1403fa @b8460f48 "
      "@a9016bf5 @a941dffa @aa1a03e0 wait_for_completion_timeout")
print("V222_OID stop=0x67b70 callback=0x67b70 wait=0x67b70")
