# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
src = root / "slot-b-v53-wifi/src"
pg = Path(sys.argv[2]) / "drivers/clk/mediatek/clk-mt6781-pg.c"
if sha256(pg.read_bytes()).hexdigest() != "3f04f9a849615d2494c8e0a19d03f2423a00cc4951caa3a990c73b8bd148e9a2":
    raise SystemExit("pg")
s = pg.read_text()
pf = (src / "consys/miel-consys-preflight.c").read_text()
seq = (src / "consys/sequence.h").read_text()
native = (src / "pwrap/native32.h").read_text()
for suffix, bank, mask in (("", "", 0x16000), ("_1", "1", 0x40000)):
    for reg, field in ((suffix, "PROT"), ("_STA1" + suffix, "ACK")):
        name = "INFRA_TOPAXI_PROTECTEN" + reg
        offset = re.search(r"#define " + name + r"\s+INFRACFG_REG\((0x\w+)\)", s)[1]
        if not re.search(r"\[" + field + bank + r"\]\s*= \{ PF_INFRA, " + offset + ", " + hex(mask), pf):
            raise SystemExit(name)
    if f"a->prot{bank} = p->read(p, SP_INFRA, SP_ACK{bank});" not in native:
        raise SystemExit("sample")
clocks = (src / "scpsys/clocks.h").read_text()
if "SP_PROT = 0x220, SP_ACK = 0x228, SP_PROT1 = 0x250, SP_ACK1 = 0x258" not in clocks:
    raise SystemExit("offsets")
if re.findall(r"spm_write\(INFRA_TOPAXI_PROTECTEN(?:_1)?_SET, CONN_PROT_STEP(\d)_0_MASK\)", s) != list("1234"):
    raise SystemExit("order")
steps = []
for n in range(1, 5):
    tag = f"CONN_PROT_STEP{n}_0"
    bit, ack = re.findall(tag + r"(?:_ACK)?_MASK\s+\(\(0x1 << (\d+)\)\)", s)
    bank = "_1" if n == 1 else ""
    if bit != ack or f"spm_read(INFRA_TOPAXI_PROTECTEN_STA1{bank}) & {tag}_ACK_MASK" not in s:
        raise SystemExit(tag)
    steps.append(1 << int(bit))
if steps != [0x40000, 0x4000, 0x2000, 0x10000]:
    raise SystemExit("steps")
print("/* SPDX-License-Identifier: GPL-2.0-only */")
print("static const u32 steps248[] = { " + ", ".join(map(hex, steps)) + " };")
print("static bool match248(u32 ack, bool power)\n{")
print("\t" + seq[seq.index("u32 prot = BIT"):].splitlines()[0])
# Изолируем только два условия ACK, остальные проверки остаются вне модели.
expr = seq[seq.index("(a.prot & prot)"):seq.index("!!(a.ccif")].strip().removesuffix(" ||")
print("\treturn !(" + expr.replace("a.prot1", "ack").replace("a.prot", "ack") + ");\n}")
