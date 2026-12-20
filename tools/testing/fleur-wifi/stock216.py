"""Настройка IstLoop и пути возврата из цикла IST в модуле Xiaomi."""
import re
import subprocess
import sys
from stock145 import check, wifi

strings = subprocess.check_output(
    ["aarch64-linux-gnu-readelf", "-p", ".rodata.str1.1", sys.argv[1]], text=True, errors="replace")
if not re.search(r"\[\s*71cc\]\s+IstLoop$", strings, re.M):
    raise SystemExit("V216_NAME")
for addr, kind in zip(("1a020", "1a024", "1a028", "1a030"),
                      ("G0_NC", "G1_NC", "G2_NC", "G3")):
    if not re.search(rf"^\s*{addr}: R_AARCH64_MOVW_UABS_{kind}\s+\.rodata.str1.1\+0x71cc$", wifi, re.M):
        raise SystemExit("V216_RELOC")
# X25 = адаптер + 0xe0580, смещение записи 1412 даёт 0xe0b04.
check(wifi, "wlanInitFeatureOption", "@5280b00b @72a001cb @8b0b0019 @52800402 "
      "@aa1303e0 wlanCfgGetUint32 @b9058720")
check(wifi, "nicProcessIST", "@52816088 @72a001c8 @b8686801 nicProcessISTWithSpecifiedCount")
check(wifi, "nicProcessISTWithSpecifiedCount",
      "@71000d1f @540002e1 @2a0103f4 @34000681 @2a1f03f5 @34000161 "
      "nicProcessIST_impl @110006b5 @6b15029f @54fffcc1 @1400000b "
      "kalDevReadIntStatus @52800228 @72b80028 @321f0108 @710002bf "
      "@1a9f0114 @14000002 @2a1f03f4 @2a1403e0")
print("V216_CONFIG IstLoop default=32 offset=0xe0b04 exhausted=0 empty=0xc0010013")
