"""Проверка архивных модулей и исходного состояния v378. Только локальные файлы."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
import tarfile

from lk355 import require
from receive345 import valid

vendor, archive, report = map(Path, sys.argv[1:])
frame = report.read_bytes().strip()
require(valid(frame) and frame.startswith(b"MIEL378 slot=B "), "MIEL378")
fields = dict(word.split(b"=", 1) for word in frame.split()[1:])
for key, expected in {"emi": "snapshot", "stop": "profile-mismatch", "control31": "match",
                      "lock": "unknown", "gps": "unknown", "dma": "unknown"}.items():
    require(fields[key.encode()] == expected.encode(), key)
for n in (18, 27, 29):
    require(fields[f"r{n}".encode()] == b"zero:unknown", "range")
    require(fields[f"apc{n}".encode()] == b"00000000:00000000", "APC")


def check(path, digest, function, calls, instructions=()):
    require(sha256(path.read_bytes()).hexdigest() == digest, path.name)
    text = subprocess.check_output(["aarch64-linux-gnu-objdump", "-dr",
                                    "--disassemble=" + function, path], text=True)
    body = text.split(f"<{function}>:", 1)[1]
    for pc, target in calls:
        require(re.search(rf"^\s*{pc:x}:\s+R_AARCH64_CALL26\s+{target}$", body, re.M), target)
    for pc, word in instructions:
        require(re.search(rf"^\s*{pc:x}:\s+{word}\s", body, re.M), hex(pc))


wmt = vendor / "wmt_drv.ko"
wifi = vendor / "wlan_drv_gen4m.ko"
wmth = "98bba98f551bf15a0eadf31c00acab1e79ffcb7cbe8af6549b95c740a70a2a75"
wifih = "f93168c5de4a2037d6c2534545c793ee66086df7a67354201b3c51132e3874e3"
check(wmt, wmth, "mtk_wmt_probe", [(0x10acc, "__memset_io")])
check(wmt, wmth, "consys_emi_mpu_set_region_protection",
      [(0x4ab4, "mtk_emimpu_init_region"), (0x4ac4, "mtk_emimpu_set_addr"),
       (0x4ad4, "mtk_emimpu_set_apc"), (0x4ae4, "mtk_emimpu_set_apc"),
       (0x4aec, "mtk_emimpu_set_protection")], [(0x4aa8, "52800361")])
check(wifi, wifih, "mtk_axi_probe", [(0xf1da0, "dma_alloc_from_dev_coherent"),
      (0xf1ee8, "kalSetDrvEmiMpuProtection"), (0xf2420, "mtk_wcn_wmt_wlan_reg")])
check(wifi, wifih, "kalSetDrvEmiMpuProtection",
      [(0x42c, "mtk_emimpu_init_region"), (0x480, "mtk_emimpu_set_addr"),
       (0x490, "mtk_emimpu_set_apc"), (0x4a0, "mtk_emimpu_set_apc"),
       (0x4ac, "mtk_emimpu_lock_region"), (0x4b4, "mtk_emimpu_set_protection")],
      [(0x428, "52800241"), (0x4a8, "52800021")])

# source324.py проверяет хеш архива и путь очистки общей памяти.
with tarfile.open(archive) as src:
    path = ("MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/"
            "connectivity/wlan/core/gen4m/os/linux/hif/axi/axi.c")
    text = " ".join(src.extractfile(path).read().decode().split())
    pos = 0
    for marker in ("static int axiAllocHifMem(", "KAL_DMA_ALLOC_COHERENT(",
                   "kalSetDrvEmiMpuProtection(grMem.pucRsvMemBase, 0, grMem.u4RsvMemSize)",
                   "axiAllocRsvMem(TX_RING_SIZE", "static int mtk_axi_probe(",
                   "axiDmaSetup(pdev, prDriverData)", "#if AXI_CFG_PREALLOC_MEMORY_BUFFER",
                   "axiAllocHifMem(pdev, prDriverData)", "mtk_wcn_wmt_wlan_reg(&rWmtCb)"):
        pos = text.index(marker, pos) + len(marker)
print("V379_SOURCE_OK control31=match targets=zero lock=unknown gps=unknown dma=unknown")
