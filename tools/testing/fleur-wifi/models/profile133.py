"""Путь таблицы AXI для адресов чипа и проверка остановки WLAN."""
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

    soc = lines("chips/soc2_1x1/soc2_1x1.c", "19e59d50d222cab07f430d3863c9e68d21e7d207283e39296b2fb5f4de73eac8")
    pdma = lines("os/linux/hif/common/hal_pdma.c", "86f0e4ab32dd854d4deba5957265a11680db28d0f2a2d4747773c2d1b51874d9")
    hal = lines("include/nic/hal.h", "ef134e269639aab7b496f66c580892385349092f89faf5817372539e6689b55d")
    wlan = lines("common/wlan_lib.c", "efd6a54267554f75b0728f0b068a403c754640fb91035613efe0480b3da00432")

print("static const struct { u32 u4ChipAddr, u4BusAddr, u4Range; } table133[] = {")
print("\n".join(soc[37:78]))
print("static bool map133(u32 u4ChipAddr, u32 *pu4BusAddr) {")
print("\n".join(pdma[2634:2636] + pdma[2642:2663]).replace("prBusInfo->bus2chip", "table133"))
print("\n".join(hal[396:412]))
gate = " ".join(wlan[1486:1489]).strip()[3:].split("{")[0]
print("static bool stop133(bool d0, u32 flags, bool removed) { return",
      gate.replace("prAdapter->rAcpiState == ACPI_STATE_D0", "d0")
          .replace("wlanIsChipNoAck(prAdapter)", "noack130(flags)")
          .replace("kalIsCardRemoved(prAdapter->prGlueInfo)", "removed"), "; }")
