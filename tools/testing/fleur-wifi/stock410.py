"""Сопоставление команд v410 с модулем WMT Xiaomi из v132."""
from pathlib import Path
import re
import subprocess
import sys

from stock131 import check, module

path = sys.argv[1]
dis = module(path, "4ca66da05017f1179a7f980a3308063592b5276574719ac131ddefba3f815979")
# После проверки длины ветвление для события 0x14 идёт за osal_memcmp.
check(dis, "wmt_core_init_script_retry",
      "@6b08005f @54000701 @394127e8 @7100511f @540000a0 osal_memcmp @35000800 @23e9c")
check(dis, "consys_get_options", "@52819500 @72a0e100 @d65f03c0")
sections = subprocess.check_output(["aarch64-linux-gnu-objdump", "-h", path], text=True)
base = int(next(l.split()[5] for l in sections.splitlines() if " .data " in l), 16)
blob = Path(path).read_bytes()
symbols = subprocess.check_output(["aarch64-linux-gnu-nm", "-S", path], text=True)
# В файле есть одноимённые таблицы других чипов. Берём именно таблицы SoC.
offsets = [(0x4fd8, 0x4fdd), (0x4fe7, 0x4ff0), (0x4fd8, 0x4ff6),
           (0x4d68, 0x51b3), (0x51b8, 0x51bd), (0x538d, 0x51ce),
           (0x4e20, 0x54c4), (0x5610, 0x5618), (0x565b, 0x5660)]
names = ("QUERY_STP", "SET_STP", "QUERY_STP", "SET_CHIP_ID",
         "QUERY_A_DIE", "COEX_IS_LTE_PROJ", "BT_TSSI_FROM_WIFI_CONFIG",
         "WIFI_ANT_SWAP", "CORE_START_RF_CALIBRATION")
src = Path(__file__).with_name("stp410.inc").read_text(encoding="utf-8")
rows = re.findall(r'\{ "(\w+)", (\d+), (\d+), \{([^}]+)\}, \{([^}]+)\}', src)
for (stage, nt, nr, tx, rx), (a, b), name in zip(rows, offsets, names, strict=True):
    for suffix, address, size, text in (("CMD", a, nt, tx), ("EVT", b, nr, rx)):
        label = "WMT_" + name + "_" + suffix
        if stage == "query" and suffix == "EVT":
            label += "_DEFAULT"
        if stage == "adie" and suffix == "EVT":
            size = "5"
        if stage == "coex" and suffix == "EVT":
            label = "WMT_COEX_SPLIT_MODE_EVT"
        if stage == "tssi" and suffix == "EVT":
            label = "WMT_BT_TSSI_FROM_WIFI_EVENT"
        if f"{address:016x} {int(size):016x} d {label}" not in symbols.splitlines():
            raise SystemExit(label)
        reference = bytearray(blob[base + address:base + address + int(size)])
        if label == "WMT_SET_CHIP_ID_CMD":
            reference[5:7] = (0x6781).to_bytes(2, "little")
        if stage == "tssi" and suffix == "CMD":
            reference[4:] = bytes((0x10, 3, 0x80, 0x0e))
        if stage == "ant" and suffix == "CMD":
            reference[6:] = bytes((0, 2))
        if reference != bytes(int(word, 0) for word in text.split(",")):
            raise SystemExit(label + " mismatch")
    print("V410_STOCK_OK", stage, nt, nr)
