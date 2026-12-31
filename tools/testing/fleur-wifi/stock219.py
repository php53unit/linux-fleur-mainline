"""Сопоставление константы OID и проверок поля адаптера."""
import re
from stock145 import check, wifi

# Проверяем всё тело, чтобы исключить чтение состояния между записями.
body = wifi.split("<wlanoidQueryAcpiDevicePowerState>:\n", 1)[1].split("\n\n", 1)[0]
if re.findall(r"^\s*[0-9a-f]+:\s+([0-9a-f]{8})\b", body, re.M) != [
        "52800088", "2a1f03e0", "b9000068", "b9000028", "d65f03c0"]:
    raise SystemExit("V219_QUERY")
check(wifi, "wlanGetAcpiState", "@528ecc88 @72a00048 @b8686800 @d65f03c0")
check(wifi, "nicProcessISTWithSpecifiedCount",
      "@528ecc88 @72a00048 @b8686808 @71000d1f @540002e1")
check(wifi, "wlanAdapterStop",
      "wlanOffClearAllQueues @528ecc88 @72a00048 @b8686a88 @35000328 "
      "@35000288 kalIsResetting @2a080128 @35000168 kalIsCardRemoved "
      "@72001c1f @540000e1 halHifPowerOffWifi halHifSwInfoUnInit")
print("V219_POWER query=4 length=4 result=0 field=0x27664 ist_skip=3 stop_requires=0")
