"""Распространение кода выключения на путях остановки и удаления WLAN."""
import re
from stock178 import check, wifi

check(wifi, "wlanPowerOffWifi", "halHifPowerOffWifi @5296b208 @72a00228 @38286a7f "
      "@f9400bf3 @a8c27bfd @d65f03c0")
check(wifi, "wlanAdapterStop", "wlanOffClearAllQueues @35000328 @35000288 kalIsResetting "
      "@35000168 kalIsCardRemoved @540000e1 @5296b208 @72a00228 halHifPowerOffWifi "
      "@390002df @f94002a0 halHifSwInfoUnInit wlanOffUninitNicModule @2a1f03e0 @d65f03c0")
check(wifi, "wlanProbe", "@2a1f03e1 wlanAdapterStop @f9401260 @f9444001 glBusFreeIrq")
check(wifi, "wlanRemove", "@2a1f03e1 wlanAdapterStop @f94002a8 @910013e1 @aa1503e0 "
      "@f9400108 @f9409d08 @d63f0100 @362801a8 @394013e3 kalPrintLog glBusFreeIrq glBusRelease")
# Проверяем отсутствие ветвления между возвратом и заменой x0.
for addr, ops in ((0x1ed80, "94000000 390002df f94002a0 94000000"),
                  (0x72d78, "94000000 f94002a8 910013e1 aa1503e0 f9400108 f9409d08 d63f0100")):
    for i, op in enumerate(ops.split()):
        if not re.search(rf"^\s*{addr + 4*i:x}:\s+{op}\b", wifi, re.M):
            raise SystemExit("V179_CALL_SITE")
print("V179_STOP outer=0 remove_own_slot=312 probe_own_between_stop_and_free_irq=0")
