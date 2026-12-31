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
    regs = lines("include/nic/mt66xx_reg.h", "c61aaceedf0b8bd505670708860d5c360a2b93db60a858b6524ba0bf16a945dd")
    hdr = lines("os/linux/hif/common/include/hif_pdma.h", "6a6742e34578134defb85025ad3e68e7f287da8e29638d5ef614f60f9dd95cf7")

# Сохраняем ветку soc2_1x1 и порядок записей. Регистры заменены массивом.
print(*[regs[i-1] for i in (480, 544, 547, 550, 553, 559)], sep="\n")
print(*hdr[167:169], *hdr[183:185], sep="\n")
print(*regs[935:947], sep="\n")
print("static void program141(struct bank141 *bank, u32 index, u64 addr) {")
print("u32 offset, ext_offset, phy_addr_ext, phy_addr = (u32)addr;")
print("struct ring141 ring = {.u4RingSize = 16}, *prRxRing = &ring;")
body = "\n".join(pdma[1939:1948] + pdma[1980:1986] +
                 asic[994:996] + asic[997:1003])
for field, name in zip(("base", "cnt_addr", "cidx_addr", "didx_addr", "ext_ctrl_base"),
                       ("CTRL0", "CTRL1", "CTRL2", "CTRL3", "BASE_PTR_EXT")):
    body = body.replace("prBusInfo->host_rx_ring_" + field, "WPDMA_RX_RING0_" + name)
print(body.replace("u4SwRingIdx", "index").replace("rx_ring->Cell[0].AllocPa", "addr")
      .replace("rx_ring->", "prRxRing->").replace("kalDevRegWrite(prGlueInfo,", "write141(bank,")
      .replace("HAL_MCR_WR(prAdapter,", "write141(bank,"))
print("}")
print(regs[825], *regs[876:900], *regs[931:933], sep="\n")
print("static u32 disable141(u32 word) { union WPDMA_GLO_CFG_STRUCT GloCfg = {.word = word};")
print(*asic[689:691], sep="\n")
print("return GloCfg.word; }")
