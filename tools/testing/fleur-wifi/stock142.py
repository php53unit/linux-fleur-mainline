import sys

from stock131 import check, module

path = sys.argv[1]
wifi = module(path, "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
# Порядок блоков ELF отличается от порядка переходов во время SER.
check(wifi, "halHwRecoveryFromError",
      "@371013e4 @372008c4 @371813e4 del_timer_sync nicSerReInitBeaconFrame "
      "kalDevKickCmd kalDevKickData halRxReceiveRFBs halRxReceiveRFBs nicSerStartTxRx "
      "kalSetTxEvent2Hif mod_timer nicSerStopTxRx kalSetRxProcessEvent halWpdmaAllocRing "
      "@52801fe1 @52800042 @aa1603e0 nicFreePendingTxMsduInfo wlanClearPendingCommandQueue halWpdmaInitTxRing "
      "halWpdmaInitRxRing @52882101 @52800102 @52882101 @52800022 kalDevRegWrite "
      "@52882101 @52800042 kalDevRegWrite")
check(wifi, "halHwRecoveryTimeout", "glSetRstReason glResetTrigger")
check(wifi, "halSetDrvSer", "@52882101 @52800202 kalDevRegWrite")
check(wifi, "halProcessSoftwareInterrupt",
      "@52883e01 kalDevRegRead @52883e01 kalDevRegWrite halHwRecoveryFromError")
