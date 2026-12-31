"""Приоритет первого байта поля адаптера над выбором по ADIE."""
import re
import subprocess
import sys
from stock145 import check, wifi

check(wifi, "kalGetFwFlavorByPlat",
      "@528000a0 mtk_wcn_wmt_ic_info_get @2a0003f4 @528cc6a8 @6b08029f "
      "@540000a1 @52800c28 @52800020 @39000268 @14000002 @2a1f03e0")
check(wifi, "kalGetFwFlavor",
      "@b4000140 @52996808 @72a00228 @f8686808 @b40000c8 @39400108 "
      "@39000028 @d65f03c0 @aa0103e0 kalGetFwFlavorByPlat")
check(wifi, "soc2_1x1ConstructFirmwarePrio",
      "@d10033a1 @781f43bf kalGetFwFlavor wlanGetEcoVersion "
      "@12001c06 @d10033a5 @52800044 _kalSnprintf")
strings = subprocess.check_output(
    ["aarch64-linux-gnu-readelf", "-p", ".rodata.str1.1", sys.argv[1]],
    text=True, errors="replace")
if not re.search(r"\[\s*8c22\]\s+%s_%u%s_%u\.bin$", strings, re.M):
    raise SystemExit("V230_FORMAT")
print("V230_FLAVOR field=0x11cb40 selector=5 adie=0x6635 suffix=a ip_set=2")
