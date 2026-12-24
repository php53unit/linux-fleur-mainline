"""Таблица ECO и первый кандидат имени для soc2_1x1."""
from stock230 import check, re, strings, subprocess, sys, wifi

path = sys.argv[1]
data = subprocess.check_output(["aarch64-linux-gnu-objcopy", "-O", "binary",
                                "-j", ".data", path, "/dev/stdout"])
symbols = subprocess.check_output(["aarch64-linux-gnu-objdump", "-t", path], text=True)
relocs = subprocess.check_output(["aarch64-linux-gnu-objdump", "-r", "-j", ".data", path], text=True)
for addr, name in (("8d78", "apucSoc2_1x1FwName"), ("8d88", "soc2_1x1_eco_table"),
                   ("ac70", "mt66xx_chip_info_soc2_1x1"), ("2d60", "g_eco_info")):
    if not re.search(rf"^0+{addr}\s+g\s+O\s+\.data\s+\w+ {name}$", symbols, re.M):
        raise SystemExit("V237_SYMBOL")
if not (re.search(r"^0+ad00\s+R_AARCH64_ABS64\s+soc2_1x1_eco_table$", relocs, re.M)
        and re.search(r"^0+8d78\s+R_AARCH64_ABS64\s+\.rodata.str1.1\+0x0+172ad$", relocs, re.M)
        and re.search(r"\[\s*172ad\]\s+WIFI_RAM_CODE_soc2_2$", strings, re.M)):
    raise SystemExit("V237_LINK")
if data[0x8d88:0x8d90] != bytes((0, 0, 10, 1, 0, 0, 0, 0)) or data[0x2d60:0x2d63] != bytes((255, 0, 0)):
    raise SystemExit("V237_DATA")
check(wifi, "wlanGetEcoVersion", "nicGetChipEcoVer @2a0003f3 @2a1303e0")
check(wifi, "nicGetChipEcoVer",
      "@g_eco_info @f9404988 @1100058c @8b2c090d @350000ce @3500008f @3400016f "
      "@6b0901df @54fffea1 @6b0a01bf @54fffe41 @6b0b01bf @54fffdc1 @14000005 "
      "@51000589 @7100019f @1a8903e9 @92401d2c @8b0c0908 @39400d00")
check(wifi, "soc2_1x1ConstructFirmwarePrio", "@apucSoc2_1x1FwName wlanGetEcoVersion _kalSnprintf")
print("V237_ECO prefix=WIFI_RAM_CODE_soc2_2 hw=0 rom=0 factory=10 match=1 fallback=1")
