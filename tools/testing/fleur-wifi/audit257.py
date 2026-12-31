# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

root = Path(sys.argv[1]) / "slot-b-v19-wifi"
def inspect(path, digest, expected):
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit(path.name)
    asm = subprocess.check_output(["aarch64-linux-gnu-objdump", "-dr", path], text=True)
    callers = []
    init = []
    lock = []
    fn = ""
    for line in asm.splitlines():
        label = re.match(r"^[0-9a-f]+ <(.+)>:", line)
        if label:
            fn = label[1]
        call = re.search(r"R_AARCH64_(?:CALL|JUMP)26\s+(\w+)", line)
        if not call:
            continue
        if call[1] == "kalSetDrvEmiMpuProtection":
            callers.append(fn)
        if call[1] == "mtk_emimpu_lock_region":
            lock.append(fn)
        if fn == "init_module" and call[1] in ("miel_wmt_require_emi", "kalSetDrvEmiMpuProtection", "wiphy_register"):
            init.append(call[1])
    if sorted(callers) != expected or "kalSetDrvEmiMpuProtection" not in lock:
        raise SystemExit("calls")
    return init

old = inspect(Path(sys.argv[2]), "02920dcfae9124b46de6108292243804114a72b41d8c4c06905aef37e4cbb240",
              ["init_module", "mtk_axi_probe"])
stock = inspect(Path(sys.argv[3]), "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749",
                ["mtk_axi_probe"])
if old != ["miel_wmt_require_emi", "kalSetDrvEmiMpuProtection", "wiphy_register"] or stock != ["wiphy_register"]:
    raise SystemExit("init")
policy = (root / "src/emi/miel-policy.h").read_text()
print("/* SPDX-License-Identifier: GPL-2.0 */")
print(policy[policy.index("#define MIEL_DOMAINS"):policy.index("#endif")].rstrip())
