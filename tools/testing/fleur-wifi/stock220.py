"""Таблица исключений OID и интервалы таймера Xiaomi."""
import re
import subprocess
import sys
from stock145 import check, wifi

def dump(*args):
    return subprocess.check_output(["aarch64-linux-gnu-objdump", *args, sys.argv[1]], text=True)

if not re.search(r"^0+28d8\s+g\s+O\s+\.data\s+0+18 apfnOidWOTimeoutCheck$",
                 dump("-t"), re.M):
    raise SystemExit("V220_TABLE")
data = dump("-r", "-j", ".data")
for offset, handler in zip(("28d8", "28e0", "28e8"),
                           ("RftestSetTestMode", "RftestSetAbortTestMode", "SetAcpiDevicePowerState")):
    if not re.search(rf"^0+{offset}\s+R_AARCH64_ABS64\s+wlanoid{handler}$", data, re.M):
        raise SystemExit("V220_HANDLER")
for addr, symbol in (("21180", "apfnOidWOTimeoutCheck"), ("211d0", "fgIsBusAccessFailed")):
    if not re.search(rf"^\s*{addr}: R_AARCH64_MOVW_UABS_G0_NC\s+{symbol}$", wifi, re.M):
        raise SystemExit("V220_RELOC")
check(wifi, "wlanoidTimeoutCheck",
      "@2a1f03e0 @54000640 @540005e0 @54000580 @52851a08 @72a001c8 "
      "@38686a68 @35000148 kalIsResetting @2a080128 @340002e8 "
      "@52802594 @14000010 @52802594 @14000002 @5280fa14 "
      "@52850d08 @72a001c8 @2a1403e2 cnmTimerStartTimer @52800020")
print("V220_TIMER exclusions=3 acpi_set=skip acpi_query_ms=2000 no_ack_ms=300")
