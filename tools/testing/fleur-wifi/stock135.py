"""Сверка пути RX DMA и поведения после ожидания в штатном WLAN Xiaomi."""
import re
import subprocess
import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
relocs = subprocess.check_output(["aarch64-linux-gnu-objdump", "-r", "-j", ".data", path], text=True)
if not re.search(r"^0+9010\s+R_AARCH64_ABS64\s+asicPdmaConfig$", relocs, re.M):
    raise SystemExit("V135_PDMA")
print("soc2_1x1_bus_info+0xf0 asicPdmaConfig")
check(wifi, "halHifSwInfoUnInit", "del_timer_sync halUninitMsduTokenInfo halWpdmaFreeRing")
check(wifi, "halHifSwInfoInit", "halWpdmaAllocRing @blr halWpdmaInitTxRing halWpdmaInitRxRing @blr")
check(wifi, "halWpdmaWaitIdle", "@12800016 @52800157 @52884101 kalDevRegRead @6a17007f "
      "@54000340 __udelay @110006d6 @6b1302df @54fffeab")
check(wifi, "asicPdmaConfig", "@52800c81 @52807d02 halWpdmaWaitIdle @52884181 @12800002 "
      "@aa1303e0 kalDevRegWrite @360000f4 halEnableSlpProt halHifRst halDisableSlpProt")
check(wifi, "halWpdmaAllocRxRing", "@531036d9 @12b7ffe1 @0a01016a @2a19014a @2900a50a")
check(wifi, "halWpdmaInitRxRing", "@51000508 kalDevRegWrite kalDevRegWrite kalDevRegWrite")
check(wifi, "halWpdmaGetRxDmaDoneCnt", "@b86b6934 @b86c6933 kalDevRegRead @51000689 @7107fd3f "
      "@6b13011f @0b080120 @0b090100")
check(wifi, "halRxWaitResponse", "wlanIsChipNoAck kalDevPortRead")
check(wifi, "kalDevPortRead", "kalDevRegRead halWpdmaGetRxDmaDoneCnt @34001880 @37f80228 "
      "@36ffff68 @b90006c9 kalDevRegWrite")
