"""Вход в диагностику при ошибке получения владения и условие сброса."""
import re
import sys
import tarfile
from stock131 import check, module

wifi = module(sys.argv[1], "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749")
check(wifi, "halSetDriverOwn", "@b840a2e8 @340000a8 @54000c24 @f9400288 "
      "@f940e508 @b4000068 @aa1403e0 @d63f0100 @b840e2e8 @31000508 "
      "@b800e2e8 @540002a2 @f9401108 @b4000068 @d63f0100 @f940f908 "
      "@b4000068 @d63f0100 @52800040 glSetRstReason glResetTrigger "
      "jiffies_to_msecs @b840a2e8 @11000508 @b800a2e8")

# Между ADDS и B.CS должна остаться только запись без изменения флагов.
if not re.search(r"e59d8:\s+31000508[^\n]*\n\s*e59dc:\s+b800e2e8[^\n]*\n"
                 r"\s*e59e0:\s+540002a2\s+b\.(?:cs|hs)\s+e5a34\b", wifi):
    raise SystemExit("V167_CARRY")
root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(sys.argv[2]) as archive:
    header = archive.extractfile(root + "include/pwr_mgt.h").read()
    source = archive.extractfile(root + "os/linux/hif/common/hal_pdma.c").read()
if not re.search(rb"^#define LP_OWN_BACK_FAILED_RESET_CNT\s+5\s*$", header, re.M):
    raise SystemExit("V167_THRESHOLD")
body = source.split(b"static void halDriverOwnTimeout(", 1)[1].split(b"\n}", 1)[0]
if not re.search(rb"u4OwnFailedLogCount\+\+;\s*if \(prAdapter->u4OwnFailedLogCount >\s*"
                 rb"LP_OWN_BACK_FAILED_RESET_CNT\)", body):
    raise SystemExit("V167_SOURCE")
print("V167_LOG_COUNT source_after_gt=5 module_after_ne=0 reason=2")
