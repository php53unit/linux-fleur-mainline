"""Проверка пути от программной маски до допуска RX при SER."""
import re
from stock171 import check, objdump, relocs, wifi

slot = 0x8f20 + 424
words = objdump("-s", "-j", ".data", f"--start-address={slot}", f"--stop-address={slot+8}")
if not re.search(rf"^\s*{slot:x}\s+00000000 00000000\s", words, re.M):
    raise SystemExit("V172_STATUS")
for match in re.finditer(r"^([0-9a-f]+)\s+R_", relocs, re.M):
    if slot <= int(match[1], 16) < slot + 8:
        raise SystemExit("V172_RELOC")
check(wifi, "kalDevReadIntStatus", "@aa0103f4 @b900003f @720006bf @54000080 @321f0108 @b9000288")
check(wifi, "nicProcessISTWithSpecifiedCount", "@34000681 @52977508 @72a00228 @8b080278 "
      "@f940d508 @b40002a8 @b9400308 @34000088 @321f0108 @b90007e8 @34000161 "
      "nicProcessIST_impl @110006b5 @6b15029f @54fffcc1 kalDevReadIntStatus @b9400308 @35fffda8")
check(wifi, "nicProcessIST_impl", "@721f043f @540000c0 nicProcessRxInterrupt @121d7508")
check(wifi, "nicProcessRxInterrupt", "nicSerIsRxStop @72001c1f @540000a1 "
      "halProcessRxInterrupt kalSetRxProcessEvent")
check(wifi, "nicSerIsRxStop", "@5296b328 @72a00228 @38686808 @121f1908 @7100091f @1a9f17e0")
print("V172_IST status_slot=0x90c8 retry_bit=1 SER=0x11b599 stop=2,3")
