"""Извлекаем проверки готовности без доступа к шине."""
import hashlib
import sys
import tarfile

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(sys.argv[1]) as archive:
    def source(path, digest):
        data = archive.extractfile(root + path).read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(path)
        return data.decode()

    hal = source("wlan/core/gen4m/include/nic/hal.h", "ef134e269639aab7b496f66c580892385349092f89faf5817372539e6689b55d")
    wlan = source("wlan/core/gen4m/common/wlan_lib.c", "efd6a54267554f75b0728f0b068a403c754640fb91035613efe0480b3da00432")
    pdma = source("wlan/core/gen4m/os/linux/hif/common/hal_pdma.c", "86f0e4ab32dd854d4deba5957265a11680db28d0f2a2d4747773c2d1b51874d9")

start = hal.index("#define HAL_WIFI_FUNC_READY_CHECK")
print(hal[start:hal.index("} while (0)", start)+11])
print("static bool driver132(struct glue132 *prGlueInfo, bool resetting)")
print("\n".join(wlan.splitlines()[662:665]).replace("kalIsResetting()", "resetting"))
print("static bool hif132(void)")
print("\n".join(pdma.splitlines()[3115:3120]))
