"""Извлекаем только функцию управления калибровкой во временную сборку."""
from hashlib import sha256
from pathlib import Path
import sys
import tarfile

path = Path(sys.argv[1])
if sha256(path.read_bytes()).hexdigest() != "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248":
    raise SystemExit("archive mismatch")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/"
with tarfile.open(path) as archive:
    def read(name):
        return archive.extractfile(root + name).read().decode()

    soc = read("common_main/core/wmt_ic_soc.c")
    log = read("debug_utility/connsys_debug_utility.c")
    header = read("debug_utility/connsys_debug_utility_emi.h")
    platform = read("common_main/platform/mt6781.c")

if "consys_calibration_backup_restore_support(VOID)\n{\n\treturn 1;" not in platform:
    raise SystemExit("calibration support")
if "gWiFiCalAddrOffset = wifiOffset;" not in soc or "WMT_CORE_GET_RF_CALIBRATION_CMD" not in soc:
    raise SystemExit("calibration event")
for marker in ("CONNLOG_READY_PATTERN_BASE 56", "CONNLOG_READY_PATTERN_BASE_SIZE 8"):
    if marker not in header:
        raise SystemExit(marker)
pos = log.index("static int connlog_ring_buffer_init(void)\n{")
for marker in ("connlog_set_ring_buffer_base_addr();", "connlog_buffer_init(CONNLOG_TYPE_GPS);",
               "connlog_set_ring_ready();", "if (connlog_ring_buffer_init())", "if (connlog_eirq_init("):
    pos = log.index(marker, pos) + len(marker)
if 'ready_str[] = "EMIFWLOG"' not in log:
    raise SystemExit("ready")
start = soc.index("static INT32 mtk_wcn_soc_do_calibration(void)\n{")
Path("cal328.inc").write_text(soc[start:soc.index("\n}", start) + 2] + "\n")
