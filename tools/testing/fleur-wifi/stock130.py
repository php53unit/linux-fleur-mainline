"""Статическая проверка модуля из vendor. Загрузка модуля в ядро не требуется."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys

if len(sys.argv) != 2:
    raise SystemExit("python3 stock130.py wlan_drv_gen4m.ko")
path = Path(sys.argv[1]).resolve()
data = path.read_bytes()
digest = hashlib.sha256(data).hexdigest()
if digest != "385115f0919230b01884f2d3609f47ad579d675359b85a971333368b9b122749":
    raise SystemExit("Неизвестный SHA-256 модуля, профиль v130 неприменим")
print("fleur V14.0.6.0.TKERUXM wlan_drv_gen4m.ko SHA256", digest)
print(re.search(rb"vermagic=[^\0]+", data).group().decode())

# Сверяем AArch64 и релокации конкретной сборки. Одних строк журнала недостаточно.
text = subprocess.check_output(["aarch64-linux-gnu-objdump", "-dr", str(path)], text=True)
def verify(name, patterns):
    body = text.split("<" + name + ">:\n", 1)[1].split("\n\n", 1)[0]
    tail = body
    for pattern in patterns:
        match = re.search(pattern, tail)
        if not match:
            raise SystemExit(name + " " + pattern)
        tail = tail[match.end():]
    print(name, "OK")
    return body

read = verify("kalDevRegRead", [
    r"mov\s+w23, #0xfeed", r"movk\s+w23, #0xdead, lsl #16",
    r"cmp\s+w8, w23", r"b\.ne\s+ec084", r"mov\s+w1, #0x1010",
    r"movk\s+w1, #0x8002, lsl #16", r"CALL26\s+halChipToStaticMapBusAddr",
    r"cmp\s+w8, w23", r"b\.ne\s+ec084", r"CALL26\s+wlanIsChipNoAck",
    r"b\.eq\s+ec1a0", r"mov\s+w0, #0xb\b", r"CALL26\s+glSetRstReason",
    r"mov\s+w1, wzr", r"CALL26\s+glResetTrigger"])
init = verify("halHifSwInfoInit", [r"\bret\b"])
if "0xdead0001" in read or "0x80efffff" in init or b"Enable Host CSR timeout mechanism" in data:
    raise SystemExit("Неожиданный признак HOST_BUS_TIMEOUT")
print("HOST_BUS_TIMEOUT direct markers absent")
verify("wlanIsChipNoAck", [r"CALL26\s+kalIsResetting", "fgIsBusAccessFailed"])
verify("glResetInit", [r"\.text\+0xc3924"])
verify("glResetTrigger", ["fgIsResetting", r"CALL26\s+queue_work_on"])
verify("mtk_wifi_trigger_reset", [r"tbz\s+w8, #1", r"CALL26\s+mtk_wcn_set_connsys_power_off_flag",
                                   r"CALL26\s+mtk_wcn_wmt_assert_keyword"])
verify("glResetCallback", [r"CALL26\s+wifi_reset_start", r"strb\s+wzr, \[x8\]",
                           r"strb\s+wzr, \[x9\]", r"bl\s+\w+ <mtk_wifi_reset_main>"])
verify("mtk_wifi_reset_main", [r"CALL26\s+wifi_reset_end"])
