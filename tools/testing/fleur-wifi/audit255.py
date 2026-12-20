# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import gzip
import subprocess
import sys
from elftools.elf.elffile import ELFFile

root = Path(sys.argv[1])
archive = (root / "slot-b-v65-wifi-boot/files/miel-v65-wifi.cpio.gz").read_bytes()
if sha256(archive).hexdigest() != "e82cae085c306d74c6816e6138e0eb289508db68b1937309bdd69309917a02d9":
    raise SystemExit("initramfs")
raw = gzip.decompress(archive)
def cpio(*args):
    return subprocess.check_output(["cpio", "--quiet", *args], input=raw)

names = [n for n in cpio("-it").decode().splitlines() if n.endswith(".ko")]
if len(names) != 14 or len(set(names)) != len(names):
    raise SystemExit("modules")
# Извлекаем только таблицы символов в памяти, без распаковки в рабочее дерево.
symbols = {}
for name in names:
    elf = ELFFile(BytesIO(cpio("-i", "--to-stdout", name)))
    symbols[name] = {sym.name: sym["st_shndx"] for sym in elf.get_section_by_name(".symtab").iter_symbols()}
for entry, provider in (("miel_v32_probe", "miel-pwrap.ko"),
                        ("miel_vcn18_pulse47", "miel-wifi-resources.ko")):
    if "__ksymtab_" + entry not in symbols[provider]:
        raise SystemExit(entry)
    if any(table.get(entry) == "SHN_UNDEF" for table in symbols.values()):
        raise SystemExit("import " + entry)
if symbols["miel-wifi-resources.ko"].get("miel_vcn18_commit44") != "SHN_UNDEF":
    raise SystemExit("commit44")
old = root / "slot-b-v19-wifi"
if "MIEL19 Gen4m WMT_EMI27=-95 before_wiphy=1" not in (old / "tests/board.txt").read_text():
    raise SystemExit("board")
if "return miel_submit(&bounds, r, NULL);" not in (old / "src/emi/miel-emi.c").read_text():
    raise SystemExit("EMI")
print("/* SPDX-License-Identifier: GPL-2.0 */")
print((old / "src/check/miel-gen4m.inc").read_text().rstrip())
