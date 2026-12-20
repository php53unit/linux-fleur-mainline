"""Два запроса владения и парное освобождение ссылок HIF."""
import re
from stock146 import check, wifi

check(wifi, "nicpmSetDriverOwn", "halSetDriverOwn @a8c17bfd @d65f03c0")
check(wifi, "halSetDriverOwn", "@528ecd48 @72a00048 @8b080017 @91004ae8 @885f7d09 "
      "@11000529 @880a7d09 @35ffffaa @394002e8 @34001c28")
check(wifi, "wlanAcquirePowerControl", "nicpmSetDriverOwn @12001c08 @7100051f @54000141 "
      "@528ecd68 @72a00048 @39400109 @7100053f @540000c1 @2a1f03e0 @3900011f "
      "@32020be0 @14000002 @2a1f03e0")
check(wifi, "hif_thread", "wlanReleasePowerControl wlanAcquirePowerControl @52800020 "
      "test_and_clear_bit @37000088 kalIsResetting @54000120 @1a9f07e1 wlanIST")
# После BL следующая инструкция заменяет w0 номером бита IRQ.
if not re.search(r"79ce4: R_AARCH64_CALL26\s+wlanAcquirePowerControl\s+79ce8:\s+52800020", wifi):
    raise SystemExit("V175_RETURN")
check(wifi, "wlanIST", "nicpmSetDriverOwn @528ecd48 @72a00048 @38686a68 @34000168 "
      "@36000074 nicEnableInterrupt @2a1f03e1 nicpmSetFWOwn nicProcessIST")
check(wifi, "wlanReleasePowerControl", "@2a1f03e1 nicpmSetFWOwn")
check(wifi, "nicpmSetFWOwn", "halSetFWOwn")
check(wifi, "halSetFWOwn", "@528ecf8a @72a0004a @8b0a0009 @885f7d2a @5100054a "
      "@880b7d2a @35ffffab @528ecd69 @72a00049 @38696809 @340009a9 "
      "@528ecd29 @72a00049 @8b090015 @b84132a9 @350008e9")
print("V175_PM fw=0x2766a sleepy=0x2766b refs=0x2767c failure=0xc0000001")
