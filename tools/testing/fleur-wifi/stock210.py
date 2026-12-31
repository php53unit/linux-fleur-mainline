"""Проверки HALT и fgIsResetting до первого ожидания HIF."""
import re
from stock208 import check, wifi

check(wifi, "hif_thread",
      "@b900ca88 set_user_nice @394822a8 @f90023f5 @37007668 "
      "@1400000d @37006c88 kalIsResetting @72001c1f @54006c21 "
      "@ea1a011f init_wait_entry prepare_to_wait_event "
      "@f85b83a8 @39400108 @36280168 @f94023e9 @528f7208 complete")
check(wifi, "kalIsResetting", "@d2800008 @f2a00008 @f2c00008 @f2e00008 @39400100 @d65f03c0")
for offset, kind in (("c34c4", "G0_NC"), ("c34c8", "G1_NC"),
                     ("c34cc", "G2_NC"), ("c34d0", "G3")):
    if not re.search(rf"^\s*{offset}: R_AARCH64_MOVW_UABS_{kind}\s+fgIsResetting$", wifi, re.M):
        raise SystemExit("V210_RESET " + offset)
print("V210_ENTRY halt=0x79a9c reset=0x79be4 target=0x7a968 signal=0x7a9ac")
