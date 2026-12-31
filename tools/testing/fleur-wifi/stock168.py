"""Интервал повторной диагностики и обнуление счётчиков владения."""
import sys
from stock131 import check, module

wifi = module(sys.argv[1], "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
# x23 указывает на адаптер + 0x2766a. Через стек сохраняются адреса
# метки времени (+0x27670) и селектора интервала (+0x11afa8).
check(wifi, "halSetDriverOwn", "@528ecd48 @72a00048 @8b080017 @394002e8 @34001c28 "
      "@528ece09 @72a00049 @5295f50a @72a0022a @8b090008 @f90013e8 @8b0a0009 "
      "@a902afe9 jiffies_to_msecs @2a0003f5 @350012c8 @4b1502db @7120037f "
      "@540000a8 @a942dbe8 @52805dca @b9400108 @7100051f @5280fa08 @1a8a0113 "
      "@b840a2e8 @340000a8 @b84062e9 @4b1302aa @6b09015f @54000c24 "
      "glResetTrigger jiffies_to_msecs @f94013e8 @b9000100 @b840a2e8 @11000508 "
      "@b800a2e8 @14000020 @5280003b @140000de @34000308 @5280003b @390002ff @f800a2ff")
print("V168_GAP selector=0x11afa8 eq1=2000 other=750 timestamp=0x27670 clear=0x27674+8")
