"""Публикация готовности и отдельный байт kalSetHalted в модуле Xiaomi."""
import re
from stock212 import check, wifi

check(wifi, "wlanOnWhenProbeSuccess",
      "@2a0203f6 @aa0103f3 @aa0003f5 @72001edf @54000121 kalPerMonInit "
      "@52800028 @52800020 @8b190276 @b9021aa8 update_driver_loaded_status "
      "@2a1f03e0 kalSetHalted")
check(wifi, "kalSetHalted", "@d2800008 @f2a00008 @f2c00008 @f2e00008 @39000100 @d65f03c0")
for addr, kind in (("80034", "G0_NC"), ("80038", "G1_NC"),
                   ("8003c", "G2_NC"), ("80040", "G3")):
    if not re.search(rf"^\s*{addr}: R_AARCH64_MOVW_UABS_{kind}\s+\.data\+0x4598$", wifi, re.M):
        raise SystemExit("V213_HALT " + addr)
print("V213_READY glue=536 loaded=1 halted=.data+0x4598 hif_flags=520")
