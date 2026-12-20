"""Сохраняем порядок ветвей штатного halPrintHifDbgInfo без доступа к HIF."""
import hashlib
import sys
import tarfile

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(sys.argv[1]) as archive:
    dbg = archive.extractfile(root + "os/linux/hif/common/dbg_pdma.c").read()
    soc = archive.extractfile(root + "chips/soc2_1x1/soc2_1x1.c").read()
if hashlib.sha256(dbg).hexdigest() != "a7f968f6c4a70ee0e176e207714229c3736597fa113eda346d2b3d864c1d392d":
    raise SystemExit("V166_DBG")
if (hashlib.sha256(soc).hexdigest() != "19e59d50d222cab07f430d3863c9e68d21e7d207283e39296b2fb5f4de73eac8"
        or b"dumpwfsyscpupcr" in soc):
    raise SystemExit("V166_SOC")
body = dbg.decode().split("void halPrintHifDbgInfo(IN struct ADAPTER *prAdapter)\n", 1)[1].split("\n}", 1)[0]
body = body.replace("halCheckHifState(prAdapter);", "prAdapter->trace = 1;")
body = body.replace("halDumpHifDebugLog(prAdapter);", "prAdapter->trace = prAdapter->trace * 10 + 2;")
body = body.replace('DBGLOG(HAL, ERROR, "Skip due to FW own.\\n");', "prAdapter->trace = 3;")
print("static void debug166(struct adapter166 *prAdapter)", body, "\n}")
