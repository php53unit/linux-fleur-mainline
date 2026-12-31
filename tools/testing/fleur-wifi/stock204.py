"""Доступы после сигнала HIF и ожидание завершения в модуле Xiaomi."""
from stock145 import check, wifi

# X21 сохраняется в SP+64, X20 = X21+0x67b10 в SP+96.
check(wifi, "hif_thread",
      "@f9444015 @528f6208 @72a000c8 @8b0802b4 @f90033f4 @f90023f5 "
      "@f94023e9 @528f7208 @72a000c8 @8b080120 complete "
      "@b40000b9 @39430328 @36000068 @aa1903e0 __pm_relax "
      "@aa1903e0 wakeup_source_unregister @f94033f3 @362001a8 "
      "@12800008 @f9009e7f @b900ca68")
check(wifi, "wlanOffStopWlanThreads",
      "@528f7208 @72a000c8 @8b080260 wait_for_completion_interruptible "
      "@528f8a08 @72a000c8 @8b080260")
print("V204_HIF signal=0x67b90 later_zero64=0x67c48 later_minus_one32=0x67bd8")
