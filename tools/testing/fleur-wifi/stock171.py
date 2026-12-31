"""Выбор обработчика RX и повторное чтение программной маски."""
import re
from stock170 import check, objdump, relocs, wifi

slot = 0x8f20 + 288
words = objdump("-s", "-j", ".data", f"--start-address={slot}", f"--stop-address={slot+8}")
if not re.search(rf"^\s*{slot:x}\s+00000000 00000000\s", words, re.M):
    raise SystemExit("V171_HANDLER")
for match in re.finditer(r"^([0-9a-f]+)\s+R_", relocs, re.M):
    if slot <= int(match[1], 16) < slot + 8:
        raise SystemExit("V171_RELOC")
# w21 сохраняет статус, а ldrb из x20 повторяется после обработки RX1.
check(wifi, "halProcessRxInterrupt", "@f9400008 @f9400108 @f9409108 @b4000088 "
      "@d63f0100 @1400001e @b8696915 @52977508 @72a00228 @8b080274 sched_clock "
      "@37080075 @39400288 @360800a8 @52800021 @2a1f03e2 halRxReceiveRFBs "
      "@37000075 @39400288 @360000a8 @52800022 @2a1f03e1 halRxReceiveRFBs")
print("V171_DEFAULT slot=0x9040 initial=0 irq_snapshot=1 mask_offset=0x11bba8 order=1,0")
