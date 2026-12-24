"""Извлекаем путь после чтения HIF и условия подавления повторного сброса."""
import hashlib
import re
import sys
import tarfile
from pathlib import Path

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(Path(sys.argv[1]).parent / "mtk.tar.gz") as archive:
    def source(path, digest):
        data = archive.extractfile(root + path).read()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit(path)
        return data.decode()

    kal = source("os/linux/hif/common/kal_pdma.c", "d5266a0b70f993be8c38f8b518219273bb1b1270287ecc61c7d03f2ae33090bb")
    wlan = source("common/wlan_lib.c", "efd6a54267554f75b0728f0b068a403c754640fb91035613efe0480b3da00432")

start = wlan.index("fgIsNoAck =", wlan.index("wlanIsChipNoAck(IN"))
expr = wlan[start:wlan.index(";", start)].split("=", 1)[1]
expr = expr.replace("#if CFG_CHIP_RESET_SUPPORT", "").replace("#endif", "")
expr = expr.replace("prAdapter->fgIsChipNoAck", "(flags & 1)")
expr = expr.replace("kalIsResetting()", "(flags & 2)").replace("fgIsBusAccessFailed", "(flags & 4)")
print("static bool noack130(u32 flags) { return", expr, "; }")

# Первое чтение уже вернулось. Механизм DEADFEED переиспользуем из v129.
start = kal.index("if (kalIsChipDead", kal.index("kalDevRegRead(IN"))
end = kal.index("\n\t} else {", start)
body = re.sub(r"DBGLOG\(.*?;", "", kal[start:end], flags=re.S)
body = body.replace("kalIsChipDead(prGlueInfo, u4Register, pu4Value)",
                    "dead129(&word, false, mapped, chip)")
body = body.replace("wlanIsChipNoAck(prAdapter)", "noack130(flags)")
body = body.replace("glSetRstReason(RST_REG_READ_DEADFEED)", "reason130 = 11")
body = re.sub(r"GL_RESET_TRIGGER\(prAdapter,\s+RST_FLAG_CHIP_RESET\)", "request130()", body)
print("static bool read130(u32 word, bool mapped, u32 chip, u32 flags) {")
print(body.replace("FALSE", "false"))
print("return true;\n}")
