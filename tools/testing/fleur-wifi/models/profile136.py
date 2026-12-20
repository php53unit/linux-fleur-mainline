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
    axi = lines("os/linux/hif/axi/axi.c", "9bc05c7293828549e3e3c26a03301eb9b5e5a88d7d9a14bb49152eb6321f7077")
    regs = lines("include/nic/mt66xx_reg.h", "c61aaceedf0b8bd505670708860d5c360a2b93db60a858b6524ba0bf16a945dd")
    soc = lines("chips/soc2_1x1/soc2_1x1.c", "19e59d50d222cab07f430d3863c9e68d21e7d207283e39296b2fb5f4de73eac8")

# При пустом callback soc2_1x1 исполняет стандартную пару записей HIF.
if soc[254].strip() != ".hifRst = NULL,":
    raise SystemExit("V136_CALLBACK")
print("\n".join(regs[578:581]))
for start, end in [(1620, 1625), (3188, 3212), (3214, 3221)]:
    body = "\n".join(pdma[start-1:end])
    if not body.startswith("static "):
        body = "static " + body
    print(body.replace("struct GLUE_INFO", "struct trace136")
          .replace("halDefaultHifRst", "halHifRst")
          .replace("while (TRUE)", "while (true)"))
print("static void sequence136(struct trace136 *prGlueInfo, bool fgResetHif) {")
print("\n".join(asic[713:718]))
print("}")

# Путь кольца событий 1 при успешном выделении памяти AXI.
print("static void clear136(struct buffer136 *prDmaBuf) {", axi[1248], "}")
