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
    asic = lines("chips/common/cmm_asic_connac.c", "929d858a5c82c4cb9874c40fe3d9e0f42d6d17fb0edfc1487c3f2dbbe74b146a")
    kal = lines("os/linux/hif/common/kal_pdma.c", "d5266a0b70f993be8c38f8b518219273bb1b1270287ecc61c7d03f2ae33090bb")

# Вместо чтения регистра задаём число занятых выборок до первого нуля.
print("static bool idle135(struct trace135 *t, int round, int wait_us) {")
print("int i = 0; u32 word;")
loop = "\n".join(pdma[1795:1799] + pdma[1801:1805] + pdma[1808:1810])
print(loop.replace(pdma[1796], "word = t->reads++ < t->busy ? t->mask : 0;")
      .replace("GloCfg.field.TxDMABusy", "(word & 2)")
      .replace("GloCfg.field.RxDMABusy", "(word & 8)")
      .replace("kalUdelay(wait_us)", "t->delay += wait_us")
      .replace("TRUE", "true").replace("FALSE", "false"))
print("static void stop135(struct trace135 *t) {")
print(asic[709].replace("halWpdmaWaitIdle(prGlueInfo", "t->idle = idle135(t"))
print(asic[711].replace("kalDevRegWrite(prGlueInfo, WPDMA_RST_PTR, ", "t->reset = ("))
print("}")
print("static u32 count135(u32 u4MaxCnt, u32 u4CpuIdx, u32 u4DmaIdx) { u32 u4RxPktCnt;")
# Для проверки арифметики используем только допустимые индексы кольца из 8 ячеек.
print("\n".join(pdma[2118:2128]))
print("static void init135(struct ring135 *prRxRing, struct desc135 *pRxD) {")
print(pdma[1610], pdma[1980], "}")
print("static void consume135(struct desc135 *pRxD) {", kal[401], "}")
