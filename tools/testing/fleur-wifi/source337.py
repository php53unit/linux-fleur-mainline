"""Извлекаем ожидаемые записи CONN из штатной последовательности Xiaomi."""
from hashlib import sha256
from pathlib import Path
import re
import sys

raw = (Path(sys.argv[1]) / "src/refs/xiaomi/drivers/clk/mediatek/clk-mt6781-pg.c").read_bytes()
if sha256(raw).hexdigest() != "3f04f9a849615d2494c8e0a19d03f2423a00cc4951caa3a990c73b8bd148e9a2":
    raise SystemExit("unexpected clk-mt6781-pg.c")
src = raw.decode()
start = src.index("int spm_mtcmos_ctrl_conn(int state)\n{")
body = src[start:src.index("\n}", start)]
bits = dict(re.findall(r"^#define (\w+)\s+\(+0x1 << (\d+)\)+", src, re.M))
ctl = 0x0d
rows = []
for reg, expr in re.findall(r"spm_write\((\w+), (.+)\);", body):
    if reg == "POWERON_CONFIG_EN":
        continue
    if reg == "CONN_PWR_CON":
        op, name = expr.split()[-2:]
        mask = 1 << int(bits[name.lstrip("~")])
        ctl = ctl | mask if op == "|" else ctl & ~mask
        rows.append(f"{{ SP_SPM, SP_CTL, BIT(20) | {ctl:#x} }}")
    else:
        _, bank, op = re.fullmatch(r"(INFRA_TOPAXI_PROTECTEN)(_1)?_(SET|CLR)", reg).groups()
        rows.append(f"{{ SP_INFRA, SP_{op}{'1' if bank else ''}, BIT({bits[expr]}) }}")
if len(rows) != 18 or ctl != 0x0d or body.count("after releasing protect has been ignored") != 4:
    raise SystemExit("unexpected CONN sequence")
# Между двумя вызовами SCPSYS владелец v333 закрывает и открывает CCIF.
rows[9:9] = ["{ SP_INFRA, SP_CG_SET, SP_CCIF }", "{ SP_INFRA, SP_CG_CLR, SP_CCIF }"]
Path("emi/order337.inc").write_text(",\n".join(rows) + "\n", encoding="ascii")
