"""Регистрация AXI IRQ и результат настройки пробуждения в Xiaomi и MiCode."""
import hashlib
import re
import sys
import tarfile
from stock145 import check, wifi

check(wifi, "glBusSetIrq", "@aa0203f3 irq_of_parse_and_map @b906ea60 @b946ea60 "
      "@52801003 @aa1f03e2 @aa1303e5 request_threaded_irq @34000240 @2a0003f5 "
      "@36280468 @14000015 @b946ea60 @52800021 irq_set_irq_wake @34000200 "
      "@362801c8 kalPrintLog @2a1f03f5 @2a1503e0")
check(wifi, "wlanProbe", "glBusSetIrq @34000aa0")
check(wifi, "glBusFreeIrq", "@aa0103f3 @b946ea60 synchronize_irq @b946ea60 @aa1303e1 free_irq")
if not re.search(r"f2e3c: R_AARCH64_MOVW_UABS_G0_NC\s+\.text\+0xf2f0c\b", wifi) or (
        "00000000000f2f0c <mtk_axi_interrupt>:" not in wifi):
    raise SystemExit("V180_ISR")
# Проверяем только первую линию и ветвь с включённым enable_irq_wake.
path = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/os/linux/hif/axi/axi.c"
with tarfile.open(sys.argv[2]) as archive:
    raw = archive.extractfile(path).read()
if hashlib.sha256(raw).hexdigest() != "9bc05c7293828549e3e3c26a03301eb9b5e5a88d7d9a14bb49152eb6321f7077":
    raise SystemExit("V180_SOURCE")
body = raw.split(b"int32_t glBusSetIrq(", 1)[1].split(b"\n}", 1)[0]
if not re.search(rb"ret = enable_irq_wake\(prHifInfo->u4IrqId\);\s*if \(ret\) \{[^}]+goto exit;", body):
    raise SystemExit("V180_WAKE")
if not re.search(rb"exit:\s*return ret;", body):
    raise SystemExit("V180_EXIT")
print("V180_IRQ handler=mtk_axi_interrupt irq_offset=1768 wake_error_source=ret wake_error_module=0")
