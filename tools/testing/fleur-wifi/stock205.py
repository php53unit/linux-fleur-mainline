"""Проверяем адреса ожиданий RX, main и отдельное завершение OID."""
from stock204 import check, wifi

check(wifi, "rx_thread", "@528f7608 @72a000c8 @8b0802a0 complete")
check(wifi, "main_thread", "wlanReleasePendingOid @528f6a08 @72a000c8 @8b0802e0 complete")
check(wifi, "wlanOffStopWlanThreads",
      "@528f7208 @72a000c8 @8b080260 wait_for_completion_interruptible "
      "__wake_up @528f7608 @72a000c8 @8b080260 wait_for_completion_interruptible "
      "__wake_up @528f6a08 @72a000c8 @8b080260 wait_for_completion_interruptible "
      "@91082261 @52800040 test_and_clear_bit @34000540 @528f6e08 @72a000c8 "
      "@8b080274 @aa1403e0 completion_done @37000480 @aa1403e0 complete @a9424ff4")
print("V205_WAIT hif=0x67b90 rx=0x67bb0 main=0x67b50 oid=0x67b70 bit=2")
