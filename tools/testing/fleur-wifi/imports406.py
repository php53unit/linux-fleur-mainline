"""Проверка импортов стека WLAN v19 для ядра и модулей образа v405."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

from boot352 import entries, unpack
from ready352 import PINS

image, build, stage = map(Path, sys.argv[1:])
blob = image.read_bytes()
if sha256(blob).hexdigest() != PINS[405]:
    sys.exit("Требуется проверенный образ v405")
_, ram, _ = unpack(blob)
files, _ = entries(gzip.decompress(ram))
available = {name for _, name, module, *_ in
             (line.split() for line in (build / "Module.symvers").read_text().splitlines())
             if module == "vmlinux"}
names = ("miel-diag", "miel-emi", "btif", "wmt_build_in_adapter",
         "wmt_drv", "wmt_chrdev_wifi", "wlan_drv_gen4m")


def symbols(path):
    imports, exports = set(), set()
    output = subprocess.check_output(["aarch64-linux-gnu-nm", str(path)], text=True)
    for line in output.splitlines():
        parts = line.split()
        if parts and parts[0] == "U":
            imports.add(parts[1])
        if parts and parts[-1].startswith("__ksymtab_"):
            exports.add(parts[-1].removeprefix("__ksymtab_"))
    return imports, exports


with tempfile.TemporaryDirectory() as directory:
    for name, (_, contents) in files.items():
        if name.endswith(".ko"):
            path = Path(directory) / Path(name).name
            path.write_bytes(contents)
            available.update(symbols(path)[1])

# Сверяем наличие экспортов. Порядок probe и фактическая привязка проверяются отдельно.
modules = {name: symbols(stage / (name + ".ko")) for name in names}
for _, exports in modules.values():
    available.update(exports)
for name, (imports, _) in modules.items():
    missing = sorted(imports - available)
    if missing:
        sys.exit(f"{name}: отсутствуют {', '.join(missing)}")
print(f"V406_IMPORTS_OK modules={len(modules)}")
