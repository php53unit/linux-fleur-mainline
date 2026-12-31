"""Проверка сборки DTB без записи образа и без изменения исходников."""
import os
from pathlib import Path
import re
import subprocess
import sys

root = Path(__file__).resolve().parents[3]
dtc = Path(os.environ["KDIR"]).resolve() / "scripts/dtc/dtc"
board = "arch/arm64/boot/dts/mediatek/mt6781-xiaomi-fleur.dts"


def compile_tree(defines):
    tree = subprocess.check_output([
        "cpp", "-nostdinc", "-I", "scripts/dtc/include-prefixes", "-undef",
        "-D__DTS__", "-x", "assembler-with-cpp", *defines, board], cwd=root)
    result = subprocess.run([dtc, "-q", "-I", "dts", "-O", "dtb", "-o", os.devnull],
                            input=tree, capture_output=True, cwd=root)
    return tree.decode(), result


source, original = compile_tree([])
print("V225_DTB exit", original.returncode)
if original.returncode:
    print(original.stderr.decode().strip())
    # Подстановка только для поиска следующей ошибки. Результат не сохраняем.
    names = sorted(set(re.findall(r"\bMT6781_(?:POWER_DOMAIN|MMSYS)_\w+", source)))
    if names:
        print("V225_UNRESOLVED", *names)
        _, diagnostic = compile_tree(["-D" + n + "=" + n.replace("MT6781_", "MT6785_")
                                      for n in names])
        print("V225_DIAGNOSTIC exit", diagnostic.returncode)
        print(diagnostic.stderr.decode().strip())
sys.exit(original.returncode)
