"""Сброс и повторная установка fgIsResetting в модуле WLAN Xiaomi."""
import re
from stock210 import check, wifi

for addresses in (("7186c", "71874", "71878", "71884"),
                  ("c3a48", "c3a4c", "c3a50", "c3a54")):
    for addr, kind in zip(addresses, ("G0_NC", "G1_NC", "G2_NC", "G3")):
        if not re.search(rf"^\s*{addr}: R_AARCH64_MOVW_UABS_{kind}\s+fgIsResetting$", wifi, re.M):
            raise SystemExit("V211_RELOC " + addr)
check(wifi, "wlanProbe",
      "@d2800008 @f2a00008 @f2c00008 @f2e00008 @3900011f wlanNetCreate "
      "@52800024 @aa1303e0 @aa1403e1 @9400074a @340002f8 kalIsResetting "
      "@72001c1f @54002740 @32020bf6 @528000f7 @140001f5 @52856308 "
      "@2a1f03e4 @940006c7")
check(wifi, "glResetTrigger",
      "@d2800008 @f2a00008 @f2c00008 @f2e00008 @39400109 @35000ee9 "
      "@5280002a @7100107f @3900010a")
print("V211_RESET clear=0x71888 set=0xc3a90 check=0x71e28 bypass=0x71e18")
