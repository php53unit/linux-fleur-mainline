# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

base = Path(sys.argv[1]) / "modules/connectivity"
core = base / "common/common_main/core"
exp = (core / "wmt_exp.c").read_text()
func = (core / "wmt_func.c").read_text()
axi = (base / "wlan/core/gen4m/os/linux/hif/axi/axi.c").read_text()
if "gWifiProbed = 1;\n\t\tiRet = -2;" not in func or "\n\tmtk_wcn_wmt_wlan_reg(&rWmtCb);" not in axi:
    raise SystemExit("WMT")
body = exp.split("INT32 mtk_wcn_wmt_wlan_reg(", 1)[1].split("EXPORT_SYMBOL(", 1)[0]
if body.index("mtk_wcn_wlan_probe =") > body.index("if (gWifiProbed)"):
    raise SystemExit("registration")

def check(path, digest, expected):
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit(path.name)
    asm = subprocess.check_output(["aarch64-linux-gnu-objdump", "-dr", "--disassemble=mtk_axi_probe", path], text=True)
    after = asm.split("R_AARCH64_CALL26\tmtk_wcn_wmt_wlan_reg\n", 1)[1]
    if expected not in after.splitlines()[0]:
        raise SystemExit("result")
    return asm

check(Path(sys.argv[2]), "02920dcfae9124b46de6108292243804114a72b41d8c4c06905aef37e4cbb240", "adrp\tx0,")
stock = check(Path(sys.argv[3]), "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749", "b\tf19f0 ")
if not re.search(r"f19f0:.*mov\s+w19, wzr", stock) or not re.search(r"f1a58:.*mov\s+w0, w19", stock):
    raise SystemExit("return")
