"""Сопоставляем окна MT6781 с исходным probe и портом v19."""
from hashlib import sha256
from pathlib import Path
import re
import sys
import tarfile

path, work = map(Path, sys.argv[1:])
if sha256(path.read_bytes()).hexdigest() != "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248":
    raise SystemExit("archive mismatch")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/common_main/"
with tarfile.open(path) as archive:
    def read(name):
        return archive.extractfile(root + name).read().decode()

    board = read("platform/mt6781.c")
    header = read("platform/include/mt6781.h")
    probe = read("platform/mtk_wcn_consys_hw.c")
    soc = read("core/wmt_ic_soc.c")
    ctrl = read("core/wmt_ctrl.c")

port = work / "check/vendor/mediatek/kernel_modules/connectivity/common/common_main/platform"
clear = "memset_io(pConnsysEmiStart, 0, gConEmiSize);"
if any(clear not in s for s in (probe, (port / "mtk_wcn_consys_hw.c").read_text())):
    raise SystemExit("probe")
for name, value in (("OFFSET", "0x88000"), ("MEM_SIZE", "0xc8000")):
    if not re.search(r"^#define CONSYS_EMI_COREDUMP_" + name + r"\s+\(" + value + r"\)", header, re.M):
        raise SystemExit(name)
for marker in (".emi_offset = 0x58000", ".emi_size_total = (192*1024)",
               ".emi_size_gps = (32*1024)", "memset_io(*addr, 0, CONSYS_EMI_COREDUMP_MEM_SIZE)"):
    if marker not in board:
        raise SystemExit(marker)
if "pPatchinfo->addRess" not in ctrl or "patchEmiOffset + patchSize < emiInfo->emi_size" not in soc:
    raise SystemExit("patch")
if "gWiFiCalAddrOffset + gWiFiCalSize < emiInfo->emi_size" not in soc:
    raise SystemExit("calibration")
print("V326_SOURCE log=58000..87fff dump=88000..14ffff patch=dynamic")
