"""Проверка зависимостей модулей из готового образа без загрузки на ПК."""
import gzip
from pathlib import Path
import subprocess
import sys
import tempfile

from boot352 import entries
from lk355 import require

build, ram = map(Path, sys.argv[1:])
files = entries(gzip.decompress(ram.read_bytes()))[0]
init = files["init"][1]
available = {line.split()[1] for line in (build / "Module.symvers").read_text().splitlines()
             if line.split()[2] == "vmlinux"}
pos = 0
with tempfile.TemporaryDirectory(dir=".") as tmp:
    for name in ("miel-usb-clocks", "miel-pwrap", "miel-wmt-memory", "miel-consys-preflight", "miel-spm-diag", "miel-sspm-link", "miel-sspm-ctrl", "miel-wifi-resources", "prov391", "pulse393"):
        path = Path(tmp) / (name + ".ko")
        pos = init.index(b"insmod /" + path.name.encode(), pos) + 1
        path.write_bytes(files[path.name][1])
        nm = subprocess.check_output(["aarch64-linux-gnu-nm", str(path)], text=True).splitlines()
        missing = {line.split()[-1] for line in nm if line.strip().startswith("U ")} - available
        require(not missing, f"{name}: {missing}")
        available.update(line.split("__ksymtab_")[-1] for line in nm if "__ksymtab_" in line)
print("V393_SYMBOLS_OK modules=10")
