import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
# Пропуск выделения памяти оставляет проверки указателей в общем пути.
check(wifi, "halWpdmaAllocTxRing", "@360000c4 @b4000b03")
check(wifi, "halWpdmaAllocRxRing", "@36000125 @b4000f23 @36000225 @b40005e8")
check(wifi, "halWpdmaAllocRing",
      "halWpdmaAllocTxRing @36000a20 halWpdmaAllocTxRing @360008e0 "
      "halWpdmaAllocTxRing @360007a0 halWpdmaAllocTxRing @36000680 "
      "halWpdmaAllocTxRing @36000580 halWpdmaAllocRxRing @36000740 "
      "halWpdmaAllocRxRing @36000840")
