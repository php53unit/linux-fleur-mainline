import hashlib
import sys
import tarfile

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(sys.argv[1]) as archive:
    def lines(path, digest):
        data = archive.extractfile(root + path).read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(path)
        return data.decode().splitlines()

    axi = lines("os/linux/hif/axi/axi.c", "9bc05c7293828549e3e3c26a03301eb9b5e5a88d7d9a14bb49152eb6321f7077")

# Виртуальный адрес заменён ненулевым числом. Для проверки нужны только смещения.
print("static bool alloc139(struct pool139 *p, u32 u4Size, struct span139 *prMem) {")
print("\n".join(axi[486:498]).replace("grMem.", "p->")
      .replace("gWifiRsvMemSize", "p->limit").replace(" != NULL", " != 0"))
