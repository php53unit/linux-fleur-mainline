import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
# GLUE_INFO + 0x640 + 172 совпадает со смещением 1772 в обоих callback.
check(wifi, "kalDevRegWrite", "@91190016 halChipToStaticMapBusAddr @54000100 "
      "@b9000113 @14000014 @360001c8 @b4000096 @b940aec8 @11000508 @b900aec8")
check(wifi, "hifAxiGetBusCnt", "@b4000068 @b946ed00 @d65f03c0 @2a1f03e0")
check(wifi, "hifAxiClrBusCnt", "@b4000048 @b906ed1f")
check(wifi, "halShowPdmaInfo", "@52884001 kalDevRegRead @52884101 kalDevRegRead "
      "@52882001 kalDevRegRead @52883e01 kalDevRegRead @52883801 kalDevRegRead "
      "@52883a01 kalDevRegRead @52883a81 kalDevRegRead @52883b01 kalDevRegRead "
      "@52883b81 kalDevRegRead")
check(wifi, "halWpdmaWaitIdle", "@52800157 @52884101 kalDevRegRead @6a17007f")
