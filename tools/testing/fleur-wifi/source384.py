"""Сверка альтернативной последовательности питания CONN MT6781 для v384."""
from hashlib import sha256
from pathlib import Path
import sys
import tarfile

from lk355 import require

xiaomi, archive = map(Path, sys.argv[1:3])
pg = xiaomi / "drivers/clk/mediatek/clk-mt6781-pg.c"
require(sha256(pg.read_bytes()).hexdigest() ==
        "3f04f9a849615d2494c8e0a19d03f2423a00cc4951caa3a990c73b8bd148e9a2",
        "clk-mt6781-pg.c")
require(sha256(archive.read_bytes()).hexdigest() ==
        "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248",
        "mtk.tar.gz")
root = ("MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/"
        "connectivity/common/common_main/platform/mt6781_pos_gen.c")
with tarfile.open(archive) as src:
    raw = src.extractfile(root).read()
require(sha256(raw).hexdigest() ==
        "a775a6e5261184e340d4d85edb4e69961111a4dbae3e125a5574cabbdf85b303",
        "mt6781_pos_gen.c")
text = " ".join(raw.decode("utf-8").split())
start = text.index("int consys_hw_power_ctrl_mt6781_gen(int enable)")
else_at = text.index("} else {", start)
end = text.index("int polling_consys_chipid_mt6781_gen", else_at)
on, off = text[start:else_at], text[else_at:end]


def ordered(body, *markers):
    pos = 0
    for marker in markers:
        pos = body.index(marker, pos) + len(marker)


base = "conn_reg.spm_base + CONSYS_GEN_CONN_PWR_CON_OFFSET_ADDR"
pwr = "conn_reg.spm_base + CONSYS_GEN_PWR_STATUS_OFFSET_ADDR"
pwr2 = "conn_reg.spm_base + CONSYS_GEN_PWR_STATUS_2ND_OFFSET_ADDR"
infra = "conn_reg.topckgen_base + CONSYS_GEN_INFRA_TOPAXI_PROTECTEN"
pro0 = " CONSYS_REG_WRITE(" + infra + "_CLR_OFFSET_ADDR, 0x10000);"
pro1 = " CONSYS_REG_WRITE(" + infra + "_CLR_OFFSET_ADDR, 0x4000);"
pro2 = " CONSYS_REG_WRITE(" + infra + "_1_CLR_OFFSET_ADDR, 0x40000);"
pro3 = " CONSYS_REG_WRITE(" + infra + "_CLR_OFFSET_ADDR, 0x2000);"
ordered(on,
        f"CONSYS_SET_BIT({base}, (0x1 << 2));",
        f"CONSYS_REG_BIT_POLLING({pwr}, 1, 1, 10, 500, check);",
        f"CONSYS_SET_BIT({base}, (0x1 << 3));",
        f"CONSYS_REG_BIT_POLLING({pwr2}, 1, 1, 10, 500, check);",
        f"CONSYS_CLR_BIT({base}, (0x1 << 4));",
        f"CONSYS_CLR_BIT({base}, (0x1 << 1));",
        f"CONSYS_SET_BIT({base}, (0x1 << 0));",
        pro0,
        f"CONSYS_REG_BIT_POLLING({infra}_STA1_OFFSET_ADDR, 16, 0, 10, 500, check);",
        pro1,
        f"CONSYS_REG_BIT_POLLING({infra}_STA1_OFFSET_ADDR, 14, 0, 10, 500, check);",
        pro2,
        f"CONSYS_REG_BIT_POLLING({infra}_STA1_1_OFFSET_ADDR, 18, 0, 10, 500, check);",
        pro3,
        f"CONSYS_REG_BIT_POLLING({infra}_STA1_OFFSET_ADDR, 13, 0, 10, 500, check);")
ordered(off,
        " " + f"CONSYS_REG_WRITE({infra}_SET_OFFSET_ADDR, 0x2000);",
        f"CONSYS_REG_BIT_POLLING({infra}_STA1_OFFSET_ADDR, 13, 1, 10, 1000, check);",
        " " + f"CONSYS_REG_WRITE({infra}_1_SET_OFFSET_ADDR, 0x40000);",
        f"CONSYS_REG_BIT_POLLING({infra}_STA1_1_OFFSET_ADDR, 18, 1, 100, 1000, check);",
        " " + f"CONSYS_REG_WRITE({infra}_SET_OFFSET_ADDR, 0x4000);",
        f"CONSYS_REG_BIT_POLLING({infra}_STA1_OFFSET_ADDR, 14, 1, 100, 1000, check);",
        " " + f"CONSYS_REG_WRITE({infra}_SET_OFFSET_ADDR, 0x10000);",
        f"CONSYS_REG_BIT_POLLING({infra}_STA1_OFFSET_ADDR, 16, 1, 10, 1000, check);",
        f"CONSYS_SET_BIT({base}, (0x1 << 1));",
        f"CONSYS_CLR_BIT({base}, (0x1 << 0));",
        f"CONSYS_SET_BIT({base}, (0x1 << 4));",
        f"CONSYS_CLR_BIT({base}, (0x1 << 2));",
        f"CONSYS_CLR_BIT({base}, (0x1 << 3));")
print("V384_SOURCE_OK on=poll,status,protect-clear off=protect-set,iso,power-clear")
