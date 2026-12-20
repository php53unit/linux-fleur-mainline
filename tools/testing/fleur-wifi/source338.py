"""Проверяем путь питания и диагностику SYSRAM в архиве Xiaomi."""
from hashlib import sha256
from pathlib import Path
import sys
import tarfile

path = Path(sys.argv[1])
if sha256(path.read_bytes()).hexdigest() != "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248":
    raise SystemExit("archive mismatch")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/common_main/platform/"
with tarfile.open(path) as archive:
    soc, hw, dbg = (archive.extractfile(root + name).read().decode()
                    for name in ("mt6781.c", "mtk_wcn_consys_hw.c", "mt6781_dbg.c"))

pos = hw.index("consys_ic_hw_vcn18_ctrl(ENABLE)")
for step in ("consys_ic_hw_power_ctrl(ENABLE)", "consys_ic_hw_power_ctrl(DISABLE)",
             "consys_ic_set_if_pinmux(DISABLE)", "consys_ic_hw_vcn18_ctrl(DISABLE)"):
    pos = hw.index(step, pos)
start = soc.index("static INT32 consys_hw_vcn18_ctrl(MTK_WCN_BOOL enable)\n{")
body = soc[start:soc.index("\n}", start)]
pos = body.index("Turn off VCN33")
for step in ("consys_hw_vcn33_ctrl(enable)", "Turn off VCN13", "consys_hw_vcn13_ctrl(enable)",
             "udelay(300)", "regulator_disable(reg_VCN18)"):
    pos = body.index(step, pos)
start = dbg.index("struct consys_dump_item g_conn_mcu_sysram_prb[]")
probe = dbg[start:dbg.index("\n};", start)]
if probe.count("DUMP_ACT_WRITE") != 3 or probe.count("DUMP_ACT_READ") != 2 or probe.count("0x104") != 2:
    raise SystemExit("unexpected SYSRAM probe")
print("V338_SOURCE adie=VCN33_or_VCN13 delay_us=300 sysram_probe=3w2r")
