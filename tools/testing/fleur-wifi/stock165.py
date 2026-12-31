"""Диагностика перед постановкой сброса WLAN в очередь."""
import sys
from stock131 import check, module

wifi = module(sys.argv[1], "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "kalDevRegRead", "wlanIsChipNoAck @54000b80 glSetRstReason glResetTrigger")
# Переход при занятом сбросе ведёт к тому же эпилогу, что и queue_work_on.
check(wifi, "glResetTrigger", "dump_stack @39400109 @35000ee9 @3900010a "
      "@52977289 @72a00229 @8b0902d8 @b9400308 @aa1603e0 @321f1108 "
      "@b9000308 halPrintHifDbgInfo queue_work_on @a9474ff4 @a94657f6 "
      "@a9455ff8 @a94467fa @a9437bfd @52800020 @d65f03c0")
check(wifi, "halPrintHifDbgInfo", "@528ecd48 @72a00048 @38686808 @340004e8 "
      "@f9400268 @f940e508 @b4000068 @aa1303e0 @d63f0100 @d65f03c0")
