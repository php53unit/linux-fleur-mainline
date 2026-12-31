import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "mtk_axi_interrupt", "halDisableInterrupt @370000a8 kalSetIntEvent")
check(wifi, "kalSetIntEvent", "set_bit __wake_up")
check(wifi, "hif_thread", "@37007668 @37000088 kalIsResetting wlanIST complete")
# После ожидания HIF следующий адрес замещает x0 без проверки результата.
check(wifi, "wlanOffStopWlanThreads",
      "wait_for_completion_interruptible @528f8a08 @72a000c8 @8b080260 "
      "wait_for_completion_interruptible wait_for_completion_interruptible")
check(wifi, "glBusFreeIrq", "@b946ea60 synchronize_irq @b946ea60 free_irq")
