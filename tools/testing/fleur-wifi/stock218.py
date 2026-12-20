"""Проверка полного тела заглушек и отдельной записи состояния IST."""
import re
from stock145 import check, wifi

for name in ("nicpmSetAcpiPowerD0", "nicpmSetAcpiPowerD3"):
    body = wifi.split("<" + name + ">:\n", 1)[1].split("\n\n", 1)[0]
    if re.findall(r"^\s*[0-9a-f]+:\s+([0-9a-f]{8})\b", body, re.M) != [
            "52800020", "d65f03c0"]:
        raise SystemExit(name)
check(wifi, "wlanoidSetAcpiDevicePowerState",
      "nicpmSetAcpiPowerD0 @14000035 nicpmSetAcpiPowerD3 @12001c08 "
      "@7100051f @54000061 @2a1f03e0 @14000002")
check(wifi, "wlanSetAcpiState", "@528ecc88 @72a00048 @b8286801 @d65f03c0")
check(wifi, "wext_set_txpow", "@f9400260 @2a1f03e1 wlanSetAcpiState")
print("V218_ACPI D0_stub=1 D3_stub=1 oid_success=0 setter=0x27664 wext_arg=0")
