"""Проверяем ветвь WMTCHIN_ADIE и запись кэша в модуле Xiaomi."""
import re
import subprocess
import sys
from stock131 import check, module

path = sys.argv[1]
wmt = module(path, "4ca66da05017f1179a7f980a3308063592b5276574719ac131ddefba3f815979")
check(wmt, "mtk_wcn_wmt_ic_info_get", "wmt_lib_get_icinfo")
check(wmt, "wmt_lib_get_icinfo",
      "@7100141f @54000748 @1000008a @3868692b @8b0b094a @d61f0140 "
      "mtk_wcn_consys_get_adie_chipid @2a0003f3 @14000017 @2a1303e0")
for addr, target in (("3e354", ".rodata+0x2980"), ("ee0c", ".bss+0x2d88"),
                     ("ee5c", ".bss+0x2d88")):
    if not re.search(rf"^\s*{addr}: R_AARCH64_MOVW_UABS_G0_NC\s+{re.escape(target)}$", wmt, re.M):
        raise SystemExit("V233_RELOC")
ro = subprocess.check_output(["aarch64-linux-gnu-objcopy", "-O", "binary", "-j",
                              ".rodata", path, "/dev/stdout"])
# Индекс 5 выбирает смещение в инструкциях от адреса ADR.
dest = 0x3e378 + 4 * ro[0x2980 + 5]
if dest != 0x3e3d4 or not re.search(r"^\s*3e3d4: R_AARCH64_CALL26\s+mtk_wcn_consys_get_adie_chipid$", wmt, re.M):
    raise SystemExit("V233_TARGET")
check(wmt, "mtk_wcn_consys_get_adie_chipid", "@d2800008 @b9400100 @d65f03c0")
check(wmt, "mtk_wcn_consys_detect_adie_chipid",
      "osal_lock_sleepable_lock @d2800016 @b94002c8 @340000a8 "
      "osal_unlock_sleepable_lock @b94002d4 @1400007f @d63f0100 "
      "@2a0003f4 @7100041f @5400042b @b90002d4")
print(f"V233_ADIE selector=5 target={dest:#x} cache=bss+0x2d88 store=positive")
