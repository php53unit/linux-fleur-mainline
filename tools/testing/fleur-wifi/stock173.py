"""Сигнал о возврате RFB и потребление двух флагов в потоке HIF."""
from stock172 import check, wifi

check(wifi, "nicRxReturnRFB", "kalAcquireSpinLock @f9400a88 @b4000548 @52977509 "
      "@72a00229 @b90012c8 @b9400128 @340004c8 kalSetDrvIntEvent @1400000a "
      "@f9401ec8 kalReleaseSpinLock halIsPendingRx @72001c1f @540000a0 "
      "@34000068 kalSetIntEvent")
# У PDMA второй путь после снятия блокировки отключён константным возвратом.
pending = wifi.split("<halIsPendingRx>:\n", 1)[1].split("\n\n", 1)[0].splitlines()
if [line.split()[1] for line in pending] != ["2a1f03e0", "d65f03c0"]:
    raise SystemExit("V173_PENDING")
for name, op in (("kalSetIntEvent", "@52800020"), ("kalSetDrvIntEvent", "@52800260")):
    check(wifi, name, op + " set_bit @528f8608 @72a000c8 @8b080260 __wake_up")
check(wifi, "hif_thread", "wlanAcquirePowerControl @52800020 @aa1703e1 test_and_clear_bit "
      "@2a0003f3 @350000a0 @52800260 @aa1703e1 test_and_clear_bit @340003a0 "
      "@3900039f @37000088 kalIsResetting @72001c1f @54000120 @14000009 "
      "@7100027f @1a9f07e1 wlanIST")
print("V173_RFB pending=0 irq=1 driver=19 waitq=0x67c30")
