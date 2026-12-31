"""Сверка штатных путей MT6781 и извлечение проверенного гостевого ядра."""
import gzip
from hashlib import sha256
from pathlib import Path
import sys
import tarfile

from boot352 import unpack
from lk355 import require
from ready352 import PINS
from receive345 import valid

archive, image, live = map(Path, sys.argv[1:])
frame = live.read_bytes().strip()
require(valid(frame) and frame.startswith(b"MIEL375 slot=B ") and
        b"emi=snapshot r27=zero:unknown r18=zero:unknown " in frame and
        b" stop=profile-mismatch " in frame, "report")
blob = image.read_bytes()
require(sha256(blob).hexdigest() == PINS[375], "image")
kernel, ram, _ = unpack(blob)
Path("Image").write_bytes(gzip.decompress(kernel))
Path("ram.gz").write_bytes(ram)

# SHA-256 архива проверяет source324.py перед запуском этой проверки.
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
linux = "wlan/core/gen4m/os/linux/"


def order(name, *markers):
    text = " ".join(src.extractfile(root + name).read().decode().split())
    pos = 0
    for marker in markers:
        pos = text.index(marker, pos) + len(marker)


with tarfile.open(archive) as src:
    order("common/common_main/platform/mt6781.c", "#define CONSYS_ENABLE_EMI_MPU 1",
          "#define REGION_CONN 27", "gConEmiPhyBase + gConEmiSize - 1",
          "mtk_emimpu_init_region(&region, REGION_CONN)", "mtk_emimpu_set_addr(&region, start, end)",
          "DOMAIN_AP, MTK_EMIMPU_NO_PROTECTION", "DOMAIN_CONN, MTK_EMIMPU_NO_PROTECTION",
          "mtk_emimpu_set_protection(&region)", "mtk_emimpu_free_region(&region)")
    order(linux + "hif/axi/axi.c", "static int axiAllocHifMem(", "KAL_DMA_ALLOC_COHERENT(",
          "grMem.pucRsvMemBase = wifi_rsrv_mems[i].phy_base",
          "kalSetDrvEmiMpuProtection(grMem.pucRsvMemBase, 0, grMem.u4RsvMemSize)",
          "axiAllocRsvMem(TX_RING_SIZE")
    order(linux + "plat/mt6781/plat_priv.c", "void kalSetDrvEmiMpuProtection(",
          "emiPhyBase + offset + size - 1", "mtk_emimpu_init_region(&region, 18)",
          "DOMAIN_AP, MTK_EMIMPU_NO_PROTECTION", "DOMAIN_CONN, MTK_EMIMPU_NO_PROTECTION",
          "mtk_emimpu_lock_region(&region, MTK_EMIMPU_LOCK)", "mtk_emimpu_set_protection(&region)")
print("V376_SOURCE_OK conn=27 wifi=18")
