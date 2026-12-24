"""Проверяем используемые форматы локальных файлов без их публикации."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tarfile

path, launcher = map(Path, sys.argv[1:])
if sha256(launcher.read_bytes()).hexdigest() != "e06038d7e2364531670a6850541e6d216139f7b5412f1e3477b156a64525fcfe":
    raise SystemExit("launcher mismatch")
op = subprocess.check_output(["aarch64-linux-gnu-objdump", "-d", "--start-address=0x61e0",
                              "--stop-address=0x61e4", str(launcher)], text=True)
if "strb wzr, [sp, #4]" not in " ".join(op.split()):
    raise SystemExit("address byte")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/"
with tarfile.open(path) as archive:
    log = archive.extractfile(root + "debug_utility/connsys_debug_utility.c").read().decode()
    header = archive.extractfile(root + "debug_utility/connsys_debug_utility_emi.h").read().decode()
    platform = archive.extractfile(root + "common_main/platform/mt6781.c").read().decode()
    soc = archive.extractfile(root + "common_main/core/wmt_ic_soc.c").read().decode()
if "memset_io(gDev.virAddrEmiLogBase, 0, emi_config->emi_size_total)" not in log:
    raise SystemExit("log init")
for marker in ("&wifiOffset, &evtBuf[10 + gBTCalResultSize]", "&wifiLen, &evtBuf[14 + gBTCalResultSize]",
               "patchSize -= sizeof(struct wmt_rom_patch)", "patchEmiOffset = (addressByte[2] << 16)"):
    if marker not in soc:
        raise SystemExit(marker)
print("V327_SOURCE low_byte=0 log_clear=whole cal=event")
for marker in ("CONNLOG_EMI_32_BYTE_ALIGNED 32", "CONNLOG_CONTROL_RING_BUFFER_BASE_SIZE 64",
               "CONNLOG_CONTROL_RING_BUFFER_RESERVE_SIZE 32"):
    if marker not in header:
        raise SystemExit(marker)
for kind, size in zip(("mcu", "wifi", "bt", "gps"), (16, 64, 64, 32)):
    if f".emi_size_{kind} = ({size}*1024)" not in platform or \
            f"{kind}_base + CONNLOG_EMI_32_BYTE_ALIGNED" not in log:
        raise SystemExit(kind)
