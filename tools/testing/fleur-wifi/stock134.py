"""Сопоставляем поля команд и ответов в штатном модуле Xiaomi."""
import sys

from stock131 import check, module

wifi = module(sys.argv[1], "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "wlanAdapterStart", "wlanOnPreAllocAdapterMem wlanDownloadFW wlanCheckWifiFunc "
      "wlanQueryNicCapability wlanQueryNicCapabilityV2")
# Обе адресации указывают на один байт ADAPTER.
check(wifi, "wlanOnPreAllocAdapterMem", "@528ece89 @72a00049 @8b090016 @3919d2df")
check(wifi, "nicIncreaseCmdSeqNum", "@528f9c09 @72a00049 @8b090014 kalAcquireSpinLock "
      "@39402288 @11000513 @39002293 kalReleaseSpinLock")
print("seq_offset", hex(0x27674 + 1652), hex(0x27ce0 + 8))
for name in ("asicFillInitCmdTxd", "asicFillCmdTxd"):
    check(wifi, name, "nicIncreaseCmdSeqNum")
check(wifi, "wlanConfigWifiFunc", "nicTxInitCmd wlanConfigWifiFuncStatus")
check(wifi, "wlanConfigWifiFuncStatus", "nicRxWaitResponse @35000360 @39401109 @7100053f "
      "@540002c1 @39401509 @6b34013f @54000261 @39402103 @340006c3")
check(wifi, "nicGetPendingCmdInfo", "kalAcquireSpinLock @3941328b @6b35017f kalReleaseSpinLock")
check(wifi, "wlanQueryNicCapability", "wlanSendCommand nicRxWaitResponse @39401124 @7100049f")
check(wifi, "wlanQueryNicCapabilityV2", "wlanSendCommand nicRxWaitResponse @39401104 @7103b09f "
      "nicCmdEventQueryNicCapabilityV2")
