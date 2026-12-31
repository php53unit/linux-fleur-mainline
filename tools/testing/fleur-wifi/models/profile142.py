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

    pdma = lines("os/linux/hif/common/hal_pdma.c", "86f0e4ab32dd854d4deba5957265a11680db28d0f2a2d4747773c2d1b51874d9")
    hdr = lines("os/linux/hif/common/include/hif_pdma.h", "6a6742e34578134defb85025ad3e68e7f287da8e29638d5ef614f60f9dd95cf7")
    regs = lines("include/nic/connac_reg.h", "211c4e806433d630ffd9eeca046befb22deebd4a6f68ffea51747c2b906b21f0")
    hal = lines("include/nic/hal.h", "ef134e269639aab7b496f66c580892385349092f89faf5817372539e6689b55d")

print(*hal[81:88], hdr[163], *[regs[i-1] for i in (213,214,216,217,222,223,224,225)],sep=chr(10))
keep = [2867,2868,2870,2871,2872,2876,2879,2903,2904,2908,2909,2913,2914,
        2916,2917,2927,2930,2935,2944,2945,2950,2951,2956,2957,2959,2960,
        2963,2964,2969,2970,2975,2976,2978,2979,2980,2988,2989,2990,2994,
        3001,3002,3008,3009]
# Сохраняем ветвления и порядок вызовов для стандартного пути без callback.
print("static void step142(struct ser142 *s, u32 u4Status) {")
for i in keep:
    print(pdma[i-1].replace("prAdapter->rWifiVar.fgEnableSer == FALSE", "!s->enabled")
          .replace("prErrRecoveryCtrl->eErrRecovState", "s->state"))
print("static void timeout142(struct ser142 *s) {", *pdma[2809:2811], "}", sep="\n")
