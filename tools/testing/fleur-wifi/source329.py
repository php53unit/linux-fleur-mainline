"""Извлекаем фрагмент probe только во временный каталог гостя."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile

path, work = map(Path, sys.argv[1:])
if sha256(path.read_bytes()).hexdigest() != "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248":
    raise SystemExit("archive mismatch")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(path) as archive:
    probe = archive.extractfile(root + "common/common_main/platform/mtk_wcn_consys_hw.c").read().decode()
    gl = archive.extractfile(root + "wlan/core/gen4m/os/linux/gl_init.c").read().decode()
flag = "#ifdef CONFIG_MTK_CONNSYS_DEDICATED_LOG_PATH"
for marker in ("wifi_fwlog_event_func_register(consys_log_event_notification);",
               "consys_log_event_notification((int)FW_LOG_CMD_ON_OFF,"):
    pos = gl.index(marker)
    if gl.rfind(flag, 0, pos) <= gl.rfind("#endif", 0, pos):
        raise SystemExit(marker)
start = probe.index("memset_io(pConnsysEmiStart, 0, gConEmiSize);")
end = probe.index("#endif", probe.index(flag, start)) + len("#endif")
block = probe[start:end]
if block.count("consys_ic_dedicated_log_path_init(pdev)") != 1:
    raise SystemExit("probe")
Path("probe329.inc").write_text(block + "\n")
Path("narrow329.inc").write_text(block.split("\n", 1)[1] + "\n")
symbols = subprocess.check_output(["aarch64-linux-gnu-nm", str(work / "stage/wlan_drv_gen4m.ko")],
                                  text=True)
if "wifi_fwlog_event_func_register" in symbols or "consys_log_event_notification" in symbols:
    raise SystemExit("unexpected v19 log hooks")
print("V329_SOURCE clear=unconditional dedicated=conditional v19_hooks=absent")
