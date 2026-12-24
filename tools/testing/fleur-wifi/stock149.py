import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
# После ожидания DMA регистр результата x0 заменяется указателем GLUE_INFO.
check(wifi, "asicPdmaConfig",
      "@52882c01 kalDevRegRead @b9400fe8 @52882c01 @aa1303e0 @321c0102 "
      "kalDevRegWrite @72001ebf @52800c81 @52807d02 halWpdmaWaitIdle "
      "@52884181 @12800002 @aa1303e0 kalDevRegWrite @360000f4 "
      "halEnableSlpProt @aa1303e0 halHifRst halDisableSlpProt")
check(wifi, "halWpdmaWaitIdle", "@52800157 @52884101 kalDevRegRead @6a17007f "
      "@54000340 __udelay @110006d6 @6b1302df @54fffeab")
check(wifi, "halEnableSlpProt", "@52882a81 kalDevRegRead @32000102 kalDevRegWrite "
      "@910013e2 kalDevRegRead @39401be8 @37000548 glSetRstReason glResetTrigger")
