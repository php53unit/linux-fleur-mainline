"""Ветка принудительного RREADY платформы MT6781, без аппаратных обращений."""
import hashlib
import sys
import tarfile

base = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/common_main/platform/"
with tarfile.open(sys.argv[1]) as archive:
    def lines(path, digest):
        data = archive.extractfile(base + path).read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(path)
        return data.decode().splitlines()

    c = lines("mt6781.c", "4a849ac308a9b23bd909c421f10e94ec1841343fb4910b92bcb6468ff7a292e2")
    h = lines("include/mt6781.h", "141795031fd0a79ba1408a01735bf3b48496bbb5f9a20ec7f6585650c5c307dc")

print(*h[105:107], sep="\n")
print("static void rready138(struct reg138 *r, u32 enable)")
print("\n".join(c[1701:1713]).replace("conn_reg.mcu_conn_hif_pdma_base", "r->base"))
