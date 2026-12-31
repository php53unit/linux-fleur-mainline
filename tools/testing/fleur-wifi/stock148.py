import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
# Обе ветви изменения 0x4208 сходятся до записи разрешений MCU.
check(wifi, "asicPdmaConfig",
      "@12001c37 @52800061 @2a1503e2 asicPdmaIntMaskConfig @52884101 kalDevRegRead "
      "@710006ff @540001a1 @14000003 @128000a9 @0a090102 @52884101 kalDevRegWrite "
      "@52884481 @2a1f03e2 kalDevRegWrite @52883e81 @52800782 @aa1303e0 "
      "kalDevRegWrite @52882c01 kalDevRegRead halWpdmaWaitIdle halEnableSlpProt halHifRst")
check(wifi, "asicPdmaIntMaskConfig", "@52884081 kalDevRegRead @32030129 @12027929 kalDevRegWrite")
