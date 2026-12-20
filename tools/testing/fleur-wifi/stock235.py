"""Две развёрнутые последовательности опроса в MT6781."""
import re
from stock233 import check, wmt

name = "consys_adie_chipid_checking_flow"
body = wmt.split("<" + name + ">:\n", 1)[1].split("\n\n", 1)[0]
ops = {int(a, 16): op for a, op in re.findall(
    r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s", body, re.M)}
for start, bit in ((0x7678, 0), (0x7798, 5)):
    end = start + 10 * 20
    for pc in range(start, end, 20):
        # TBZ W8 переходит к одной цели. После последней задержки
        # выполнение достигает той же цели без ещё одного чтения.
        branch = 0x36000008 | (bit << 19) | ((end - pc - 4) // 4 << 5)
        if [ops[p] for p in range(pc, pc + 20, 4)] != [
                "b9400288", f"{branch:08x}", "52989580", "72a00400", "94000000"]:
            raise SystemExit("V235_POLL")
        if not re.search(rf"^\s*{pc+16:x}: R_AARCH64_CALL26\s+__const_udelay$", body, re.M):
            raise SystemExit("V235_DELAY")
check(wmt, name, "@528cc628 @6b08027f @540000e1 @91014288 @52960489 @b9000109 "
      "@14000009 @528cc6a8 @6b08027f @540000c1 @91014288 @52960589 @b9000109 "
      "@2a1f03e8 @91015289 @b9000128 @b9405a98 @53107f13 @2a1303e0")
print("V235_SPI pre_bit=0 post_bit=5 limit=10 commands=b024,b02c data=0x58 shift=16")
