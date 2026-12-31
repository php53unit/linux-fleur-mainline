"""Порядок проверок при выключении WLAN в модуле Xiaomi."""
import re
from stock170 import check, objdump, relocs, wifi

words = objdump("-s", "-j", ".data", "--start-address=0xaca8", "--stop-address=0xacb4")
if not re.search(r"^\s*aca8\s+40110281 03000000 01000000", words, re.M):
    raise SystemExit("V178_READY_MASK")
for addr, name in ((0x9050, "asicLowPowerOwnRead"), (0x9058, "asicLowPowerOwnSet")):
    if not re.search(rf"^{addr:016x}\s+R_AARCH64_ABS64\s+{name}$", relocs, re.M):
        raise SystemExit("V178_RELOC " + name)
# При неполной маске B.NE ведёт на ветвь успеха до проверки ошибок.
check(wifi, "wlanCheckWifiFunc", "jiffies_to_msecs @fgIsBusAccessFailed @12813869 @4b000135 "
      "@72001d1f @540000c0 @b81f03bf @b9403a81 @d10043a2 kalDevRegRead @b9404288 "
      "@b85f03a9 @1ac822da @0a090354 @6b1a029f @540003a1 @f9409908 @d63f0100 "
      "@350002a8 @f9409d08 @d63f0100 jiffies_to_msecs @6b1a029f @54000421 "
      "kalIsCardRemoved @32020be0 @54000b60 @39400308 @7100051f @54000b00 "
      "@2b1a02bf @540000c5 @528000a0 msleep @36280128 @2a1f03e0 @14000036 "
      "kalDevRegRead @52800220 glSetRstReason @52800061 glResetTrigger @32020be0")
check(wifi, "halHifPowerOffWifi", "nicpmSetFWOwn @2a1f03e1 wlanCheckWifiFunc "
      "@2a0003f4 nicDisableInterrupt @2a1403e0")
print("V178_OFF mask=6 timeout_ms=2500 retry_ms=5 reason=17 flags=3")
