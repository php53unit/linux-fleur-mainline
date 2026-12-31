"""Начальный указатель драйвера и наличие flavor_bin в образах v133."""
from pathlib import Path
import re
import subprocess
import tempfile
from stock133 import boot, data, dtbo, output, path, symbols

if not re.search(r"^0+ae70\s+g\s+O\s+\.data\s+0+10 mt66xx_driver_data_soc2_1x1$",
                 symbols, re.M):
    raise SystemExit("V232_SYMBOL")
relocs = output("aarch64-linux-gnu-objdump", "-r", "-j", ".data", path).decode()
if data[0xae78:0xae80] != bytes(8) or re.search(r"^0+ae7[89a-f]\s", relocs, re.M):
    raise SystemExit("V232_POINTER")
print("V232_DATA flavor_ptr=null")
# Размеры и смещения относятся только к паре образов с проверенными SHA в v133.
with tempfile.TemporaryDirectory() as tmp:
    base, patch, merged = (Path(tmp) / n for n in ("base", "patch", "merged"))
    base.write_bytes(boot[0x1db5840:0x1db5840+133390])
    patch.write_bytes(dtbo[64:64+0x110aa])
    subprocess.run(["fdtoverlay", "-i", base, "-o", merged, patch], check=True)
    for tree in (base, merged):
        node = "/wifi@18000000"
        props = output("fdtget", "-p", tree, node).splitlines()
        dts = output("dtc", "-qq", "-I", "dtb", "-O", "dts", tree)
        if b"flavor_bin" in props or dts.count(b"mediatek,wifi") != 1:
            raise SystemExit("V232_NODE")
        print("V232_DT", tree.name, node, "flavor_bin=absent")
