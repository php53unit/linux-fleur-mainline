"""Запись и чтение указателя HIF в wlanOnPreNetRegister Xiaomi."""
import re
from stock206 import check, wifi

for offset, kind in (("73b60", "G0_NC"), ("73b68", "G1_NC"),
                     ("73b70", "G2_NC"), ("73b78", "G3")):
    if not re.search(rf"^\s*{offset}: R_AARCH64_MOVW_UABS_{kind}\s+hif_thread$", wifi, re.M):
        raise SystemExit("V207_RELOC " + offset)
check(wifi, "wlanOnPreNetRegister",
      "@528f6209 @72a000c9 @8b090019 @f9008f37 @f9400261 @d2800000 "
      "@f2a00000 @f2c00000 @f2e00000 @12800002 kthread_create_on_node "
      "@aa0003f7 @b140041f @54000068 @aa1703e0 wake_up_process @f9009f37 "
      "@f9409f20 @38776901 @910063e2 sched_setscheduler")
print("V207_HIF wake=0x73b98 store=0x73b9c field=0x67c48 reload=0x73c24")
