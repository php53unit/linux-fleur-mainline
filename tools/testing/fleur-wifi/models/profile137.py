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
    axi = lines("os/linux/hif/axi/axi.c", "9bc05c7293828549e3e3c26a03301eb9b5e5a88d7d9a14bb49152eb6321f7077")
    plat = lines("os/linux/plat/mt6781/plat_priv.c", "317f9a599913c58ca85d5c86c211578aadf0e31304e4e34856b34948347c441b")
    hdr = lines("os/linux/hif/common/include/hif_pdma.h", "6a6742e34578134defb85025ad3e68e7f287da8e29638d5ef614f60f9dd95cf7")

# Состояние SER меняется после заданного числа обработок прерываний.
print(*(x for x in hdr if x.startswith("#define HIF_SER_POWER_OFF_RETRY_")), sep="\n")
print("static void shutdown137(struct trace137 *t, u32 busy) { u32 u4Retry = 0;")
print("\n".join(pdma[3047:3056] + pdma[3058:3059])
      .replace("prHifInfo->rErrRecoveryCtl.eErrRecovState !=\n\t       ERR_RECOV_STOP_IDLE", "u4Retry < busy")
      .replace("kalMsleep(HIF_SER_POWER_OFF_RETRY_TIME);", "t->delay += HIF_SER_POWER_OFF_RETRY_TIME;")
      .replace("nicProcessISTWithSpecifiedCount(prAdapter, 1);", "t->polls++;")
      .replace("wlanSendNicPowerCtrlCmd(prAdapter, TRUE);", "t->off++;"))
print("}")
print(*plat[17:19], sep="\n")
print("static void mpu137(struct trace137 *t, u64 emiPhyBase, u32 offset, u32 size) {")
print("\n".join(plat[141:165]).replace("&region", "t"))

# Отдельно извлекаем обход выделенных блоков и условие вызова WLAN remove.
print("static void free137(struct trace137 *t) {")
print("\n".join(axi[636:648]).replace("wifi_rsrv_mems", "t->blocks")
      .replace("struct wifi_rsrv_mem", "struct block137"))
print("static void remove137(struct trace137 *t) {")
print("\n".join(axi[309:313] + axi[331:332]).replace("g_fgDriverProbed", "t->probed")
      .replace("pfWlanRemove();", "t->removed++;").replace("FALSE", "false"))
print("}")
