"""Связь элемента NIC Capability V2 с интервалом из v168."""
import re
import subprocess
import sys
from stock168 import check, wifi

check(wifi, "wlanQueryNicCapabilityV2", "nicCmdEventQueryNicCapabilityV2")
check(wifi, "nicCmdEventQueryNicCapabilityV2", "@79400028 @5283fff8 @72a3ed18 "
      "@b9400769 @11002137 @b9400369 @51000529 @7100713f @54fffec8 "
      "@1ac9270a @3607fe8a @f869db28 @91002361 @8b081348 @f9400508 "
      "@d63f0100 @79400268 @17ffffec")
check(wifi, "nicCmdEventCasanLoadType", "@b9400023 @5295f508 @72a00228 @b8286803 @36280188")


def dump(*args):
    return subprocess.check_output(["aarch64-linux-gnu-objdump", *args, sys.argv[1]], text=True)


def require(text, pattern):
    if not re.search(pattern, text, re.M):
        raise SystemExit("V169_TABLE " + pattern)


require(wifi, r"68b48: R_AARCH64_MOVW_UABS_G0_NC\s+\.rodata\+0x17c0\b")
require(wifi, r"68b4c: R_AARCH64_MOVW_UABS_G0_NC\s+gNicCapabilityV2InfoTable\b")
require(dump("-t"), r"^0+1670\s+g\s+O\s+\.rodata\s+0+150\s+gNicCapabilityV2InfoTable$")
# Индекс для тега 29 читается из массива u64. В таблице шаг записи 16 байт.
index = 0x17c0 + (29 - 1) * 8
entry = 0x1670 + 20 * 16
data = dump("-s", "-j", ".rodata", "--start-address=0x17a0", "--stop-address=0x18a8")
require(data, rf"^\s*{index:x} 14000000 00000000")
require(data, rf"^\s*{entry:x} 1d000000 ")
require(dump("-r", "-j", ".rodata"),
        rf"^{entry+8:016x} R_AARCH64_ABS64\s+nicCmdEventCasanLoadType$")
print("V169_CASAN tag=29 index=20 field=0x11afa8 width=32")
