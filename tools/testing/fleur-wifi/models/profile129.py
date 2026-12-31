"""Извлекаем ветвления ARM64 без регистрации обработчиков и без MMIO."""
from pathlib import Path
import hashlib
import re
import sys
import tarfile

path = Path(sys.argv[1]) / "drivers/misc/mediatek/systracker/mt6785/systracker_platform.c"
data = path.read_bytes()
if hashlib.sha256(data).hexdigest() != "e7de1e8d286efbd3f6955d653e8394b8decf415de382667dc3039bd48fb90c4c":
    raise SystemExit(path)
src = data.decode()
s = src[src.index("static int read_timeout_handler"):src.index("static int systracker_platform_hook_fault")]
s = re.sub(r"#ifdef SYSTRACKER_TEST_SUIT.*?#endif", "", s, flags=re.S)
s = s.replace("#ifdef CONFIG_MTK_DEVAPC", "#if 1")
s = s.replace("readl(IOMEM(BUS_DBG_CON))", "status129()")
s = s.replace("systracker_watchpoint_disable()", "wp129++")
s = s.replace("devapc_vio_check()", "vio129").replace("dump_dbg_info()", "dev129++")
s = s.replace("aee_dump_backtrace(regs, NULL)", "bt129++")
# Аргументы печати тоже читают регистры. Считаем итерации вместо этих чтений.
def log_stub(match):
    line = match.group()
    if "AR_TRACKER Timeout" in line:
        return "ar129++;"
    if "AW_TRACKER Timeout" in line:
        return "aw129++;"
    if "W_TRACK_DATA_VALID" in line:
        return "data129++;"
    return "do {} while (0);"

s = re.sub(r"pr_(?:notice|debug|info)\(.*?;", log_stub, s, flags=re.S)
if any(key in s for key in ("readl", "writel", "IOMEM", "pr_", "hook_fault")):
    raise SystemExit("unexpected hardware or log call")
print(s)
base = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(Path(sys.argv[1]).parent / "mtk.tar.gz") as t:
    def get(name, sha):
        data = t.extractfile(base + name).read()
        if hashlib.sha256(data).hexdigest() != sha:
            raise SystemExit(name)
        return data.decode()

    kal = get("os/linux/hif/common/kal_pdma.c", "d5266a0b70f993be8c38f8b518219273bb1b1270287ecc61c7d03f2ae33090bb")
    hdr = get("os/linux/hif/common/include/hif_pdma.h", "6a6742e34578134defb85025ad3e68e7f287da8e29638d5ef614f60f9dd95cf7")
    mk = get("Makefile", "356c6ff28575879c533e16c4a8219914bcc1b26cf81492929f31ccc6e3dc43c3")
if "ifneq ($(filter 6873, $(WLAN_CHIP_ID)),)" not in mk:
    raise SystemExit("WLAN_CHIP_ID")
print(re.search(r"#define HIF_DEADFEED_VALUE\s+0x\w+", hdr).group())
start = kal.index("#if (CFG_ENABLE_HOST_BUS_TIMEOUT", kal.index("static inline bool kalIsChipDead"))
s = kal[start:kal.index("\n}", start)+2]
s = s.replace("#if (CFG_ENABLE_HOST_BUS_TIMEOUT == 1)", "if (enabled) {").replace("#endif", "}")
s = re.sub(r"DBGLOG\(.*?;", "do {} while (0);", s, flags=re.S)
s = re.sub(r"halChipToStaticMapBusAddr\(.*?&u4BusAddr\)", "mapped", s, flags=re.S)
s = s.replace("RTMP_IO_READ32(prHifInfo, u4BusAddr, &u4Value);", "reads129++; u4Value = chip;")
print("static bool dead129(u32 *pu4Value, bool enabled, bool mapped, u32 chip) {\nu32 u4Value;\n" + s)
