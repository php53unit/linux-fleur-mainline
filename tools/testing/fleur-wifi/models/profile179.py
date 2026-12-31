"""Сохраняем передачу результата между двумя функциями остановки."""
import hashlib
import sys
import tarfile

root = "MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/wlan/core/gen4m/"
with tarfile.open(sys.argv[1]) as archive:
    raw = archive.extractfile(root + "common/wlan_lib.c").read()
if hashlib.sha256(raw).hexdigest() != "efd6a54267554f75b0728f0b068a403c754640fb91035613efe0480b3da00432":
    raise SystemExit("V179_SOURCE")
lines = raw.decode().splitlines()
power = "\n".join(lines[1664:1670]).replace("halHifPowerOffWifi(prAdapter)", "a->result")
power = power.replace("prAdapter->fgIsCr4FwDownloaded = FALSE", "a->cr4 = false")
print("static u32 power179(struct stop179 *a) {", power, "\n}")
# Условие вызова уже извлечено в stop133. Вместо очистки очередей и
# освобождения памяти записываем порядок вызовов.
body = "\n".join(lines[1479:1496])
body = body[:body.index("ASSERT")] + "a->trace = 1;\nif (a->allowed) {\n" + body[body.index("wlanPowerOffWifi"):]
body = body.replace("WLAN_STATUS_SUCCESS", "0").replace("wlanPowerOffWifi(prAdapter);",
    "a->trace = 12; a->observed = power179(a);")
body = body.replace("halHifSwInfoUnInit(prAdapter->prGlueInfo);", "a->trace = a->trace * 10 + 3;")
body = body.replace("wlanOffUninitNicModule(prAdapter, bAtResetFlow);", "a->trace = a->trace * 10 + 4;")
print("static u32 adapter179(struct stop179 *a) {", body, "\n}")
