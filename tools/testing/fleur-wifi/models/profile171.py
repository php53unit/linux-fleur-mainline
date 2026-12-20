"""Извлечение двух условий выбора RX из halDefaultProcessRxInterrupt."""
import hashlib
import sys
import tarfile

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(sys.argv[1]) as archive:
    raw = archive.extractfile(root + "os/linux/hif/common/hal_pdma.c").read()
if hashlib.sha256(raw).hexdigest() != "86f0e4ab32dd854d4deba5957265a11680db28d0f2a2d4747773c2d1b51874d9":
    raise SystemExit("V171_SOURCE")
body = raw.decode().split("static void halDefaultProcessRxInterrupt(", 1)[1].split("\n}", 1)[0]
body = body.split("sched_clock();", 1)[1]
for ring, name in enumerate(("RX_RING_DATA_IDX_0", "RX_RING_EVT_IDX_1")):
    body = body.replace(f"rIntrStatus.field.rx_done_{ring}", f"(status & BIT({ring}))")
    body = body.replace(name, str(ring))
body = body.replace("halRxReceiveRFBs", "receive171").replace("FALSE", "false").replace("TRUE", "true")
print("static void dispatch171(struct rx171 *prAdapter) {")
print("\tu32 status = prAdapter->irq;", body, "\n}")
