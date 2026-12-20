import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
# После проверки снимка в w3 аргумент записи w2 получает постоянную маску.
check(wifi, "halProcessSoftwareInterrupt",
      "@52883e01 kalDevRegRead @b94007e3 @721e0c7f @b90006a3 @54000360 "
      "@52883e01 @52800782 @aa1403e0 @b90002a3 kalDevRegWrite "
      "@aa1303e0 halHwRecoveryFromError")
