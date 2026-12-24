#!/usr/bin/env python3
"""Проверить компоновку CCCI с экспортами ядра. Модуль всегда отказывает в загрузке."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--build", required=True, type=Path, help="каталог полной сборки ядра без FLEUR_CCCI")
args = parser.parse_args()
root = Path(__file__).resolve().parents[3]
build = args.build.resolve()
if not (build / "vmlinux.symvers").is_file():
    parser.error("нужен vmlinux.symvers полной сборки")
if "CONFIG_FLEUR_CCCI=y" in (build / ".config").read_text().splitlines():
    parser.error("ядро уже содержит CCCI")

with tempfile.TemporaryDirectory(prefix="fleur-ccci-check-") as tmp:
    source = Path(tmp) / "src"
    shutil.copytree(root / "drivers/net/wwan/fleur_ccci", source)
    for file, fn, macro in (
        ("ccci_core.c", "ccci_init", "subsys_initcall"),
        ("ccci_util_lib_main.c", "ccci_util_init", "subsys_initcall"),
        ("ccci_auxadc.c", "ccci_auxadc_init", "module_init"),
        ("modem_sys1.c", "modem_cd_init", "module_init"),
    ):
        path = source / file
        text = path.read_text()
        old = "static int __init " + fn + "("
        if old not in text or macro + "(" + fn + ");" not in text:
            raise ValueError("Изменился порядок инициализации " + file)
        text = text.replace(old, "int __init " + fn + "(")
        text = text.replace(macro + "(" + fn + ");",
                            "#ifndef MODULE\n" + macro + "(" + fn + ");\n#endif")
        path.write_text(text)
    path = source / "fleur-platform.c"
    text = path.read_text()
    old = """#ifdef MODULE
static void __exit fleur_ownership_exit(void)
{
}
module_exit(fleur_ownership_exit);
#endif"""
    if old not in text:
        raise ValueError("Изменилась модульная инициализация")
    # Проверяем компоновку. Запуск требует отдельного поставщика и порядка initcall.
    text = text.replace(old, """#ifdef MODULE
static int __init fleur_check_init(void)
{
	return -EOPNOTSUPP;
}
module_init(fleur_check_init);
#endif""")
    path.write_text(text)
    subprocess.run(["make", "-s", "-C", str(root), "O=" + str(build),
                    "ARCH=arm64", "CROSS_COMPILE=aarch64-linux-gnu-", "LOCALVERSION=",
                    "M=" + str(source), "CONFIG_FLEUR_CCCI=m",
                    "KBUILD_EXTRA_SYMBOLS=" + str(build / "vmlinux.symvers"),
                    "-j8", "modules"], check=True)
    subprocess.run(["modinfo", "-F", "vermagic", str(source / "fleur-ccci.ko")], check=True)
print("Компоновка проверена. Временный модуль удалён, загрузка запрещена.")
