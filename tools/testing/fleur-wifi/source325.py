"""Проверяем выбор объектов GPS. Код WMT остаётся в каталоге сборки."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile

path = Path(sys.argv[1])
if sha256(path.read_bytes()).hexdigest() != "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248":
    raise SystemExit("archive mismatch")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(path) as archive:
    makefile = archive.extractfile(root + "gps/Makefile").read().decode()
    core = archive.extractfile(root + "common/common_main/core/wmt_core.c").read().decode()
    funcs = archive.extractfile(root + "common/common_main/core/wmt_func.c").read().decode()
    power = archive.extractfile(root + "gps/data_link/hal/gps_dl_power_ctrl.c").read().decode()

if "void gps_dl_hal_link_confirm_dma_stop(" not in power:
    raise SystemExit("DMA helper")
for name in ("gps", "gpsl5"):
    body = funcs.split(f"\nINT32 wmt_func_{name}_off(", 1)[1].split("\n}", 1)[0]
    if "wmt_gps_suspend_ctrl == 0" not in body or f"wmt_func_{name}_ctrl(FUNC_OFF)" not in body:
        raise SystemExit(name)

for soc in (6781, 6885):
    result = subprocess.check_output([
        "make", "-s", "-f", "-", "CONFIG_MTK_GPS_SUPPORT=y", "AUTOCONF_H=dummy",
        f"CONFIG_MACH_MT{soc}=y", f'CONFIG_MTK_COMBO_CHIP="CONSYS_{soc}"', "show325"
    ], text=True, input=makefile + '\nshow325:\n\t@echo $(GPS_DL_SUPPORT) $(gps_drv-objs)\n',
       env={"PATH": "/usr/bin:/bin"}).split()
    legacy = {"stp_chrdev_gps.o", "stp_chrdev_gps2.o"}
    helper = "data_link/hal/gps_dl_power_ctrl.o"
    if soc == 6781:
        if result[0] != "n" or not legacy.issubset(result) or helper in result:
            raise SystemExit("MT6781")
    elif result[0] != "y" or helper not in result or legacy.intersection(result):
        raise SystemExit("MT6885")
    print(f"V325_SOURCE MT{soc} GPS_DL_SUPPORT={result[0]}")

start = core.index("static INT32 opfunc_func_off(P_WMT_OP pWmtOp)\n{")
end = core.index("\n}", start) + 2
Path("emi/off325.inc").write_text(core[start:end] + "\n")
