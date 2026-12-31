"""Проверка передачи результата OID и выбора между таймером и завершением."""
from stock145 import check, wifi

for name in ("wlanQueryInformation", "wlanSetInformation"):
    check(wifi, name, "@aa0103f3 @d63f0260 @2a0003f4 @362001c8 @2a1403e0 @d65f03c0")
check(wifi, "main_thread",
      "@f9416ae1 @34000068 wlanQueryInformation @14000002 wlanSetInformation "
      "@71040c1f @b902f2e0 @540000a1 @f9416ae1 wlanoidTimeoutCheck "
      "@1400003d completion_done @360001c0 @36080708 @1400002d complete")
print("V221_OID handler=720 status=752 pending=0x103 timer_only_if_pending=1")
