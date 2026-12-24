import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "wlanRemove", "wlanOffStopWlanThreads wlanAdapterStop glBusFreeIrq")
check(wifi, "wlanOffStopWlanThreads", " ".join(["wait_for_completion_interruptible"] * 3))
check(wifi, "wlanAdapterStop", "halHifSwInfoUnInit")
check(wifi, "halHifSwInfoUnInit", "del_timer_sync halUninitMsduTokenInfo halWpdmaFreeRing")
